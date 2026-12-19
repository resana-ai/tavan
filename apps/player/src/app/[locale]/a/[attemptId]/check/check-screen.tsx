"use client";

import { Play, RotateCcw } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { CheckboxField } from "@resana/ui/checkbox";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";
import { useAttempt } from "@/components/attempt-provider";
import { digits } from "@/components/exam-chrome";
import { Link } from "@/i18n/navigation";

type Level = "ok" | "warn" | "fail" | "pending";
interface Checks {
  browser: Level;
  storage: Level;
  stream: Level;
  rtt: number | null;
  width: Level;
}

async function probeStorage(): Promise<boolean> {
  try {
    localStorage.setItem("tavan.probe", "1");
    localStorage.removeItem("tavan.probe");
    return await new Promise<boolean>((resolve) => {
      const open = indexedDB.open("tavan-probe");
      const timer = setTimeout(() => resolve(false), 3000);
      open.onsuccess = () => {
        clearTimeout(timer);
        open.result.close();
        indexedDB.deleteDatabase("tavan-probe");
        resolve(true);
      };
      open.onerror = open.onblocked = () => {
        clearTimeout(timer);
        resolve(false);
      };
    });
  } catch {
    return false;
  }
}

/** The system check: browser, local storage, the live connection, round-trip time and screen width for the coding part. */
export function CheckScreen({ attemptId }: { attemptId: string }) {
  const t = useTranslations("check");
  const locale = useLocale();
  const { attempt, lowBandwidth, setLowBandwidth } = useAttempt();
  const [checks, setChecks] = useState<Checks>({
    browser: "pending",
    storage: "pending",
    stream: "pending",
    rtt: null,
    width: "pending",
  });
  const hasCoding = attempt.sections.some((s) => s.coding);

  const run = useCallback(
    async (signal: AbortSignal) => {
      if (signal.aborted) return;
      setChecks({ browser: "pending", storage: "pending", stream: "pending", rtt: null, width: "pending" });
      const browser: Level =
        typeof fetch === "function" && "indexedDB" in window && "serviceWorker" in navigator ? "ok" : "fail";
      const storage: Level = (await probeStorage()) ? "ok" : "fail";
      const samples: number[] = [];
      for (let i = 0; i < 3; i++) {
        if (signal.aborted) return;
        const start = performance.now();
        try {
          const reply = await fetch("/api/healthz", {
            cache: "no-store",
            signal: AbortSignal.any([signal, AbortSignal.timeout(3000)]),
          });
          if (reply.ok) samples.push(performance.now() - start);
        } catch {
          /* counted as a missing sample */
        }
      }
      const rtt = samples.length ? Math.round(samples.reduce((a, b) => a + b, 0) / samples.length) : null;
      const stream: Level = await new Promise<Level>((resolve) => {
        if (signal.aborted || typeof EventSource === "undefined") return resolve("warn");
        let source: EventSource;
        try {
          source = new EventSource(`/api/tv/v1/attempts/${attemptId}/stream`);
        } catch {
          return resolve("warn");
        }
        const cancel = () => done("warn");
        const timer = setTimeout(cancel, 3000);
        const done = (level: Level) => {
          clearTimeout(timer);
          signal.removeEventListener("abort", cancel);
          source.close();
          resolve(level);
        };
        signal.addEventListener("abort", cancel, { once: true });
        source.onopen = () => done("ok");
        source.onerror = cancel;
      });
      if (signal.aborted) return;
      setChecks({ browser, storage, stream, rtt, width: window.innerWidth >= 1024 ? "ok" : hasCoding ? "warn" : "ok" });
    },
    [attemptId, hasCoding],
  );

  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const check = new AbortController();
    void Promise.resolve().then(() => run(check.signal));
    return () => check.abort();
  }, [run, retry]);

  const checking = checks.browser === "pending";
  const rows: [string, Level, string][] = [
    ["browser", checks.browser, t("browser")],
    ["storage", checks.storage, t("storage")],
    ["stream", checks.stream, t("stream")],
    [
      "speed",
      checking ? "pending" : checks.rtt === null || checks.rtt > 800 ? "warn" : "ok",
      !checking && checks.rtt === null
        ? t("noResponse")
        : t("speed", { ms: checks.rtt === null ? "…" : digits(checks.rtt, locale) }),
    ],
    ["width", checks.width, hasCoding && checks.width === "warn" ? t("widthMobile") : t("width")],
  ];
  const blocked = checking || checks.browser === "fail" || checks.storage === "fail";
  const slow = checks.rtt !== null && checks.rtt > 800;
  return (
    <main id="main" className="mx-auto flex max-w-2xl flex-col gap-5 px-4 py-10">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <p className="text-muted">{t("description")}</p>
      <ul className="flex flex-col gap-2" aria-live="polite">
        {rows.map(([key, level, text]) => (
          <li key={key} className="flex items-center justify-between gap-3 rounded-md border border-line p-3">
            <span>{text}</span>
            <Badge
              tone={level === "ok" ? "success" : level === "warn" ? "warning" : level === "fail" ? "danger" : "neutral"}
            >
              {level === "pending" ? "…" : t(level)}
            </Badge>
          </li>
        ))}
      </ul>
      {slow ? (
        <Alert tone="info">
          <CheckboxField
            label={t("lowBandwidth")}
            description={t("lowBandwidthHint")}
            checked={lowBandwidth}
            onCheckedChange={(v) => setLowBandwidth(v === true)}
          />
        </Alert>
      ) : null}
      <div className="flex flex-wrap gap-3">
        {blocked ? (
          <Button disabled>
            <Play aria-hidden /> {t("proceed")}
          </Button>
        ) : (
          <Button asChild>
            <Link href={`/a/${attemptId}/rules`}>
              <Play aria-hidden /> {t("proceed")}
            </Link>
          </Button>
        )}
        <Button variant="outline" disabled={checking} onClick={() => setRetry((n) => n + 1)}>
          <RotateCcw aria-hidden /> {t("again")}
        </Button>
      </div>
    </main>
  );
}
