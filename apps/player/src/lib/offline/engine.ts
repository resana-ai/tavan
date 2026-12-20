import type { AnswerBody, LocalAnswer, Net, NetResponse, OpKind, Store, SyncState } from "./types";

const RETRY_STATUSES = new Set([0, 408, 425, 429, 500, 502, 503, 504]);

/** A paused attempt goes on later: its answers wait, unlike those of a finished one. */
const paused = (response: NetResponse) =>
  response.status === 409 && (response.json as { attempt_status?: string } | null)?.attempt_status === "paused";

/**
 * Saves answers so none is ever lost.
 *
 * Every edit is written to the device first (`save`), then sent with a versioned PUT. When the connection
 * drops the answer stays "queued", the engine retries with backoff and on the next `online` event, and the
 * person keeps working. A save that finishes while they kept typing leaves the newer text dirty (`seq`).
 * Marks, signals and section closes wait in an ordered outbox that is flushed after the answers, so a device
 * switch or a closed section never overtakes the answers typed before it.
 */
export class SyncEngine {
  private flushing: Promise<void> | null = null;
  private writes = Promise.resolve();
  private readonly unsaved = new Set<string>();
  private disposed = false;

  dispose(): void {
    this.disposed = true;
    if (this.timer) clearTimeout(this.timer);
    this.listeners.clear();
  }

  // Serialize IndexedDB read/modify/write operations without holding a lock over HTTP.
  private edit(key: string, operation: () => Promise<void>): Promise<void> {
    this.writes = this.writes.then(operation).catch(() => {
      this.unsaved.add(key);
    });
    return this.writes;
  }

  /** A completed flush may still have pending work after a retryable response. */
  async prepareSubmit(): Promise<boolean> {
    await this.writes;
    if (this.flushing) await this.flushing;
    await this.flush();
    await this.writes;
    const state = await this.state();
    return !this.disposed && state.status === "saved" && state.pending === 0;
  }

  async localAnswers(section: number): Promise<Map<string, LocalAnswer>> {
    await this.writes;
    return new Map(
      (await this.store.answers(this.attemptId))
        .filter((answer) => answer.section === section)
        .map((answer) => [answer.itemId, answer]),
    );
  }
  private timer: ReturnType<typeof setTimeout> | undefined;
  private failures = 0;
  private offlineAt: number | null = null;
  private locked = false;
  private closed = false;
  private lastError: string | undefined;
  private listeners = new Set<(state: SyncState) => void>();

  constructor(
    private readonly attemptId: string,
    private readonly store: Store,
    private readonly net: Net,
    private readonly options: {
      now?: () => number;
      debounceMs?: number;
      maxBackoffMs?: number;
      schedule?: typeof setTimeout;
    } = {},
  ) {}

  private now(): number {
    return (this.options.now ?? Date.now)();
  }

  subscribe(listener: (state: SyncState) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  async state(): Promise<SyncState> {
    const dirty = (await this.store.answers(this.attemptId)).filter((a) => a.dirty && !a.rejected).length;
    const ops = (await this.store.ops(this.attemptId)).length;
    const rejected = this.unsaved.size > 0 || (await this.store.answers(this.attemptId)).some((a) => a.rejected);
    const pending = dirty + ops;
    const status = this.closed
      ? "closed"
      : this.locked
        ? "locked"
        : rejected
          ? "rejected"
          : this.offlineAt !== null
            ? "offline"
            : pending > 0
              ? "queued"
              : "saved";
    return { status, pending, offlineSince: this.offlineAt, lastError: this.lastError };
  }

  private async emit(): Promise<void> {
    const state = await this.state();
    for (const listener of this.listeners) listener(state);
  }

  /** Write the answer to the device now; the network catches up in the background. */
  async save(itemId: string, section: number, body: AnswerBody, serverVersion = 0): Promise<void> {
    const key = `${this.attemptId}:${itemId}`;
    await this.edit(key, async () => {
      const before = await this.store.getAnswer(key);
      await this.store.putAnswer({
        key,
        attemptId: this.attemptId,
        itemId,
        section,
        body,
        version: Math.max(before?.version ?? 0, serverVersion),
        seq: (before?.seq ?? 0) + 1,
        dirty: true,
        clientSavedAt: new Date(this.now()).toISOString(),
      });
      this.unsaved.delete(key);
    });
    await this.emit();
    this.schedule(this.options.debounceMs ?? 600);
  }

  async op(kind: OpKind, method: "PUT" | "DELETE" | "POST", path: string, body?: unknown): Promise<void> {
    await this.store.addOp({
      attemptId: this.attemptId,
      kind,
      method,
      path,
      body,
      createdAt: new Date(this.now()).toISOString(),
    });
    await this.emit();
    this.schedule(kind === "signal" ? 5_000 : 0);
  }

  private schedule(ms: number): void {
    if (this.disposed) return;
    if (this.timer) clearTimeout(this.timer);
    this.timer = (this.options.schedule ?? setTimeout)(() => void this.flush(), ms);
  }

  /** The browser says the network is back (or a heartbeat succeeded): send everything waiting. */
  async reconnect(): Promise<void> {
    this.failures = 0;
    await this.flush();
  }

  flush(): Promise<void> {
    this.flushing ??= this.run().finally(() => {
      this.flushing = null;
    });
    return this.flushing;
  }

  private async run(): Promise<void> {
    if (this.disposed || this.locked || this.closed) return;
    await this.writes;
    if (this.timer) clearTimeout(this.timer);
    try {
      for (const answer of (await this.store.answers(this.attemptId))
        .filter((a) => a.dirty && !a.rejected)
        .sort((a, b) => a.section - b.section)) {
        if (!(await this.sendAnswer(answer))) return await this.finish(true);
      }
      for (const op of await this.store.ops(this.attemptId)) {
        const response = await this.send(op.method, op.path, op.body);
        if (!response) return await this.finish(true);
        if (RETRY_STATUSES.has(response.status) || paused(response)) return await this.finish(true, response);
        if (op.id !== undefined) await this.store.deleteOp(op.id); // done, or refused for good (a mark of a gone item)
        this.noteTerminal(response);
      }
      await this.finish(false);
    } catch (error) {
      this.lastError = error instanceof Error ? error.message : String(error);
      await this.finish(true);
    }
  }

  private noteTerminal(response: NetResponse): void {
    const code = (response.json as { code?: string } | null)?.code;
    if (response.status === 409 && (code === "attempt_deadline_passed" || code === "attempt_not_active"))
      this.closed = true;
    if (response.status === 409 && code === "device_session_locked") this.locked = true;
  }

  private async send(
    method: string,
    path: string,
    body?: unknown,
    headers?: Record<string, string>,
  ): Promise<NetResponse | null> {
    try {
      const response = await this.net({ method, path, body, headers });
      this.offlineAt = null;
      return response;
    } catch {
      this.offlineAt ??= this.now();
      return null;
    }
  }

  /** @returns false when the network failed and the flush should stop and retry later. */
  private async sendAnswer(answer: LocalAnswer): Promise<boolean> {
    const path = `/v1/attempts/${answer.attemptId}/responses/${answer.itemId}`;
    for (let tries = 0; tries < 2; tries++) {
      const response = await this.send(
        "PUT",
        path,
        { ...answer.body, client_saved_at: answer.clientSavedAt, queued_offline: this.failures > 0 },
        { "If-Match": `"${answer.version}"` },
      );
      if (!response) return false;
      if (response.status === 200) {
        const saved = response.json as { version: number };
        if (!Number.isInteger(saved?.version) || saved.version <= answer.version) return false;
        await this.edit(answer.key, async () => {
          const latest = await this.store.getAnswer(answer.key);
          if (latest)
            await this.store.putAnswer({ ...latest, version: saved.version, dirty: latest.seq !== answer.seq });
        });
        this.failures = 0;
        return true;
      }
      if (response.status === 412 && tries === 0) {
        const fresh = await this.send("GET", `/v1/attempts/${answer.attemptId}/sections/${answer.section}`);
        const saved = (fresh?.json as { saved?: Record<string, { version: number }> } | null)?.saved?.[answer.itemId];
        if (!fresh || !saved) return false;
        answer = { ...answer, version: saved.version };
        await this.edit(answer.key, async () => {
          const latest = await this.store.getAnswer(answer.key);
          if (latest) await this.store.putAnswer({ ...latest, version: saved.version });
        });
        continue;
      }
      if (RETRY_STATUSES.has(response.status) || paused(response)) {
        if (response.status === 503 || response.status === 429)
          this.lastError = String((response.json as { title?: string } | null)?.title ?? response.status);
        return false;
      }
      this.noteTerminal(response);
      await this.edit(answer.key, async () => {
        const latest = await this.store.getAnswer(answer.key);
        if (latest && latest.seq === answer.seq)
          await this.store.putAnswer({
            ...latest,
            dirty: this.closed || this.locked,
            rejected:
              this.closed || this.locked
                ? undefined
                : String((response.json as { title?: string } | null)?.title ?? response.status),
          });
      });
      return true;
    }
    return false;
  }

  private async finish(retry: boolean, response?: NetResponse): Promise<void> {
    if (retry) {
      this.failures += 1;
      const base = Math.min(2 ** this.failures * 500, this.options.maxBackoffMs ?? 30_000);
      this.schedule(Math.max(base, (response?.retryAfter ?? 0) * 1000));
    }
    await this.emit();
  }
}
