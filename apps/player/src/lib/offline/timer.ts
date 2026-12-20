/**
 * The exam clock the person sees. The server owns the deadline; this only shows it between heartbeats.
 *
 * While the connection is down the displayed time stands still for as long as the outage credit lasts
 * (up to 10 minutes per exam, spec §3 "تایمر"), then runs again; the server's next heartbeat has the final say.
 */
export interface TimerSnapshot {
  /** Seconds left according to the last heartbeat; null for untimed attempts. */
  remaining: number | null;
  /** Local clock (ms) when that heartbeat arrived. */
  receivedAt: number;
  /** Outage credit still available at that heartbeat, in seconds. */
  credit: number;
  /** Local clock (ms) when the connection dropped, or null. */
  offlineSince: number | null;
  /** The coding section's clock is paused while the sandbox is down. */
  paused?: boolean;
}

export function remainingNow(snapshot: TimerSnapshot, nowMs: number): number | null {
  if (snapshot.remaining === null) return null;
  if (snapshot.paused) return Math.max(0, Math.round(snapshot.remaining));
  const end = snapshot.offlineSince ?? nowMs;
  const online = Math.max(0, (end - snapshot.receivedAt) / 1000);
  const offline = snapshot.offlineSince === null ? 0 : Math.max(0, (nowMs - snapshot.offlineSince) / 1000);
  const charged = Math.max(0, offline - snapshot.credit);
  return Math.max(0, Math.round(snapshot.remaining - online - charged));
}

/** Seconds of the outage credit left right now (for the offline banner). */
export function creditLeft(snapshot: TimerSnapshot, nowMs: number): number {
  if (snapshot.offlineSince === null) return Math.max(0, snapshot.credit);
  return Math.max(0, Math.round(snapshot.credit - (nowMs - snapshot.offlineSince) / 1000));
}

/** 1:05:09 or 05:09, in Latin digits; the screen formats them for the language. */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(s % 60)}` : `${pad(m)}:${pad(s % 60)}`;
}

/** The warnings at 10 minutes and 2 minutes left, each once. */
export function crossedWarning(previous: number | null, current: number | null): 600 | 120 | null {
  if (previous === null || current === null) return null;
  for (const mark of [600, 120] as const) if (previous > mark && current <= mark) return mark;
  return null;
}
