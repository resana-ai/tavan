"use client";

import { toast } from "@resana/ui/toast";
import { useLocale, useTranslations } from "next-intl";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { SyncEngine } from "@/lib/offline/engine";
import { forgetPractice } from "@/lib/offline/practice-recovery";
import { openStore } from "@/lib/offline/store";
import { creditLeft, crossedWarning, remainingNow, type TimerSnapshot } from "@/lib/offline/timer";
import { browserNet } from "@/lib/offline/transport";
import type { AnswerBody, LocalAnswer, Net, Store, SyncState } from "@/lib/offline/types";
import type { AttemptView, Heartbeat } from "@/lib/types";

interface Ctx {
  attempt: AttemptView;
  sync: SyncState;
  remaining: number | null;
  credit: number;
  offline: boolean;
  locked: boolean;
  net: Net;
  store: Store | null;
  lowBandwidth: boolean;
  setLowBandwidth(on: boolean): void;
  rtt: number | null;
  save(itemId: string, section: number, body: AnswerBody, version?: number): Promise<void>;
  mark(itemId: string, on: boolean): Promise<void>;
  closeSection(index: number): Promise<void>;
  submit(): Promise<boolean>;
  signal(kind: "paste" | "tab_hidden" | "fullscreen_exit" | "blur", value: number, itemId?: string): void;
  localAnswers(section: number): Promise<Map<string, LocalAnswer>>;
  flush(): Promise<void>;
  report(itemId: string, reason: string, note: string): Promise<boolean>;
  marked: Set<string>;
  sandboxUp: boolean;
  runsOff: boolean;
}

const AttemptContext = createContext<Ctx | null>(null);

export function useAttempt(): Ctx {
  const ctx = useContext(AttemptContext);
  if (!ctx) throw new Error("useAttempt outside AttemptProvider");
  return ctx;
}

const HEARTBEAT_MS = 10_000;

// The API reports seconds already added to this attempt's deadline.
const availableCredit = (used = 0) => Math.max(0, 600 - used);

/**
 * Everything the exam screens share: the attempt, the answer queue, the server-owned clock with its outage
 * credit, the batched integrity signals (paste size, tab and full-screen changes only: never keystrokes or
 * clipboard contents) and the connection state. It lives in the layout, so moving between questions keeps it.
 */
export function AttemptProvider({ initial, children }: { initial: AttemptView; children: ReactNode }) {
  const t = useTranslations("exam");
  const locale = useLocale();
  const router = useRouter();
  const net = useMemo(() => browserNet(), []);
  const [attempt, setAttempt] = useState(initial);
  const [store, setStore] = useState<Store | null>(null);
  const [sync, setSync] = useState<SyncState>({ status: "saved", pending: 0, offlineSince: null });
  const [snapshot, setSnapshot] = useState<TimerSnapshot>(() => ({
    remaining: initial.time_remaining_s,
    receivedAt: Date.now(),
    credit: availableCredit(initial.disconnect_credit_s),
    offlineSince: null,
  }));
  const [now, setNow] = useState(() => Date.now());
  const [locked, setLocked] = useState(false);
  const [lowBandwidth, setLow] = useState(Boolean(initial.low_bandwidth));
  const [rtt, setRtt] = useState<number | null>(null);
  const [marked, setMarked] = useState(() => new Set(initial.marked ?? []));
  const [sandboxUp, setSandboxUp] = useState(true);
  const [runsOff, setRunsOff] = useState(false);
  const engine = useRef<SyncEngine | null>(null);
  const previous = useRef<number | null>(initial.time_remaining_s);
  const submitting = useRef(false);
  const wasOffline = useRef(false);

  useEffect(() => {
    let live = true;
    let current: SyncEngine | null = null;
    void openStore()
      .then(async (opened) => {
        if (!live) return;
        const e = new SyncEngine(initial.id, opened, net);
        current = e;
        engine.current = e;
        e.subscribe(setSync);
        const state = await e.state();
        if (!live) return;
        setSync(state);
        setStore(opened);
        await opened.putMeta(initial.id, "attempt", initial);
        if (initial.status === "in_progress") void e.flush();
      })
      .catch(() => {
        if (live) setSync({ status: "rejected", pending: 0, offlineSince: null });
      });
    return () => {
      live = false;
      current?.dispose();
      if (engine.current === current) engine.current = null;
    };
  }, [initial, net]);

  const beat = useCallback(async () => {
    const started = Date.now();
    try {
      const response = await net({ method: "POST", path: `/v1/attempts/${initial.id}/heartbeat`, body: {} });
      if (response.status === 409) {
        setLocked(true);
        return;
      }
      if (response.status !== 200) throw new Error(String(response.status));
      const hb = response.json as Heartbeat;
      const at = Date.now();
      setRtt(at - started);
      setSandboxUp(hb.sandbox_available !== false);
      setRunsOff(hb.code_runs_off === true);
      if (wasOffline.current) toast({ title: t("onlineAgain"), tone: "success" });
      wasOffline.current = false;
      setSnapshot({
        remaining: hb.time_remaining_s,
        receivedAt: at,
        credit: availableCredit(hb.disconnect_credit_s),
        offlineSince: null,
      });
      setAttempt((a) => (a.status === "in_progress" ? { ...a, status: hb.status } : a));
      if (hb.status !== "in_progress") router.replace(`/a/${initial.id}/done` as never);
      if (hb.status === "in_progress") void engine.current?.reconnect();
    } catch {
      wasOffline.current = true;
      setSnapshot((prev) => (prev.offlineSince === null ? { ...prev, offlineSince: Date.now() } : prev));
    }
  }, [initial.id, net, router, t]);

  useEffect(() => {
    if (locked || attempt.status !== "in_progress") forgetPractice();
  }, [attempt.status, locked]);

  useEffect(() => {
    if (attempt.status !== "in_progress") return;
    void Promise.resolve().then(beat);
    const interval = setInterval(() => void beat(), HEARTBEAT_MS);
    const tick = setInterval(() => setNow(Date.now()), 1000);
    const online = () => void beat();
    const offline = () => {
      wasOffline.current = true;
      setSnapshot((prev) => (prev.offlineSince === null ? { ...prev, offlineSince: Date.now() } : prev));
    };
    window.addEventListener("online", online);
    window.addEventListener("offline", offline);
    return () => {
      clearInterval(interval);
      clearInterval(tick);
      window.removeEventListener("online", online);
      window.removeEventListener("offline", offline);
    };
  }, [beat, attempt.status]);

  const remaining = remainingNow(snapshot, now);
  useEffect(() => {
    const warn = crossedWarning(previous.current, remaining);
    previous.current = remaining;
    if (warn === 600) toast({ title: t("warn10"), tone: "warning" });
    if (warn === 120) toast({ title: t("warn2"), tone: "warning" });
  }, [remaining, t]);

  const submit = useCallback(async (): Promise<boolean> => {
    if (attempt.status !== "in_progress" || submitting.current || locked || !engine.current) return false;
    submitting.current = true;
    try {
      if (!(await engine.current.prepareSubmit())) {
        submitting.current = false;
        return false;
      }
      const response = await net({
        method: "POST",
        path: `/v1/attempts/${initial.id}/submit`,
        body: {},
        headers: { "Idempotency-Key": `submit-${initial.id}` },
      });
      if (response.status === 409) setLocked(true);
      if (response.status === 200) {
        setAttempt((a) => ({ ...a, status: "submitted" }));
        router.replace(`/a/${initial.id}/done` as never);
        return true;
      }
    } catch {
      /* offline: the review screen offers the retry; the server also auto-submits at the deadline */
    }
    submitting.current = false;
    return false;
  }, [attempt.status, initial.id, locked, net, router]);

  useEffect(() => {
    if (attempt.status === "in_progress" && store && !locked && remaining === 0 && initial.time_remaining_s !== null) {
      const timer = setTimeout(() => {
        toast({ title: t("timeUp"), tone: "warning" });
        void submit();
      }, 0);
      return () => clearTimeout(timer);
    }
  }, [attempt.status, remaining, initial.time_remaining_s, locked, store, submit, t]);

  const signal = useCallback(
    (kind: "paste" | "tab_hidden" | "fullscreen_exit" | "blur", value: number, itemId?: string) => {
      const allowed = attempt.signals ?? [];
      if (kind !== "blur" && allowed.length && !allowed.includes(kind)) return;
      void engine.current?.op("signal", "POST", `/v1/attempts/${initial.id}/events`, {
        events: [
          { kind, value: Math.max(0, Math.round(value)), item_id: itemId ?? null, at: new Date().toISOString() },
        ],
      });
    },
    [attempt.signals, initial.id],
  );

  useEffect(() => {
    let hiddenAt = 0;
    const onVisibility = () => {
      if (document.visibilityState === "hidden") hiddenAt = Date.now();
      else if (hiddenAt) {
        signal("tab_hidden", Date.now() - hiddenAt);
        hiddenAt = 0;
        void beat();
      }
    };
    const onFullscreen = () => {
      if (!document.fullscreenElement) signal("fullscreen_exit", 0);
    };
    document.addEventListener("visibilitychange", onVisibility);
    document.addEventListener("fullscreenchange", onFullscreen);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      document.removeEventListener("fullscreenchange", onFullscreen);
    };
  }, [signal, beat]);

  const localAnswers = useCallback(
    async (section: number) => {
      if (!store || !engine.current) return new Map<string, LocalAnswer>();
      return engine.current.localAnswers(section);
    },
    [store],
  );

  const value: Ctx = {
    attempt,
    sync,
    remaining,
    credit: creditLeft(snapshot, now),
    offline: snapshot.offlineSince !== null,
    locked,
    net,
    store,
    lowBandwidth,
    setLowBandwidth: (on) => {
      setLow(on);
      try {
        localStorage.setItem(`tavan.low.${initial.id}`, on ? "1" : "0");
      } catch {
        /* private mode: the choice just lasts for this page */
      }
    },
    rtt,
    save: async (itemId, section, body, version) => void (await engine.current?.save(itemId, section, body, version)),
    mark: async (itemId, on) => {
      setMarked((prev) => {
        const next = new Set(prev);
        if (on) next.add(itemId);
        else next.delete(itemId);
        return next;
      });
      await engine.current?.op(
        on ? "mark" : "unmark",
        on ? "PUT" : "DELETE",
        `/v1/attempts/${initial.id}/marks/${itemId}`,
        on ? {} : undefined,
      );
    },
    closeSection: async (index) => {
      await engine.current?.flush();
      await engine.current?.op("close", "POST", `/v1/attempts/${initial.id}/sections/${index}/close`, {});
      await engine.current?.flush();
    },
    submit,
    signal,
    localAnswers,
    flush: async () => void (await engine.current?.flush()),
    report: async (itemId, reason, note) => {
      try {
        const response = await net({
          method: "POST",
          path: `/v1/attempts/${initial.id}/item-reports`,
          body: { item_id: itemId, reason, note: note || null },
        });
        return response.status === 201;
      } catch {
        return false;
      }
    },
    marked,
    sandboxUp,
    runsOff,
  };
  void locale;
  return <AttemptContext.Provider value={value}>{children}</AttemptContext.Provider>;
}
