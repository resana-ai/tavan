"use client";

import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Clock, Cloud, CloudOff, Loader2, Power } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { Link, usePathname } from "@/i18n/navigation";
import { clock } from "@/lib/offline/timer";
import { useAttempt } from "./attempt-provider";

export function digits(value: string | number, locale: string): string {
  return locale === "fa" ? String(value).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d) : String(value);
}

/** A cached Back entry must not expose editable controls after submission. */
export function ExamPages({ children }: { children: ReactNode }) {
  const { attempt } = useAttempt();
  const path = usePathname();
  const t = useTranslations("done");
  if (path.endsWith("/done") || !["submitted", "scored", "scored_provisional"].includes(attempt.status))
    return children;
  return (
    <main id="main" className="mx-auto flex max-w-xl flex-col items-start gap-4 px-4 py-12">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <Button asChild>
        <Link href={`/a/${attempt.id}/done`}>{t("viewReceipt")}</Link>
      </Button>
    </main>
  );
}

/** Time left (from the server's clock), the save indicator and the offline banner: always visible, never alarming without cause. */
export function ExamChrome({ title }: { title: string }) {
  const t = useTranslations("exam");
  const locale = useLocale();
  const { attempt, sync, store, remaining, credit, offline, locked, lowBandwidth, rtt, setLowBandwidth } = useAttempt();
  const label =
    !store && sync.status !== "rejected"
      ? t("save.checking")
      : sync.status === "saved"
        ? t("save.saved")
        : sync.status === "queued"
          ? t("save.queued", { n: digits(sync.pending, locale) })
          : sync.status === "offline"
            ? t("save.offline", { n: digits(sync.pending, locale) })
            : t(`save.${sync.status}`);
  const finished =
    usePathname().endsWith("/done") || ["submitted", "scored", "scored_provisional"].includes(attempt.status);
  const warning = !finished && remaining !== null && remaining <= 120;
  const slow = rtt !== null && rtt > 800 && !lowBandwidth;
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-surface">
      <div className="mx-auto flex min-h-14 max-w-6xl flex-wrap items-center gap-3 px-4 py-2">
        <p className="min-w-0 flex-1 truncate font-semibold">{title}</p>
        {lowBandwidth ? <Badge tone="info">{t("lowBandwidth")}</Badge> : null}
        <span
          role="status"
          aria-live="polite"
          className={`flex items-center gap-1.5 text-sm ${sync.status === "saved" ? "text-muted" : sync.status === "offline" || sync.status === "rejected" ? "text-danger-fg" : "text-warning-fg"}`}
        >
          {sync.status === "offline" ? (
            <CloudOff aria-hidden className="size-4" />
          ) : sync.status === "queued" ? (
            <Loader2 aria-hidden className="size-4 animate-spin" />
          ) : (
            <Cloud aria-hidden className="size-4" />
          )}
          {label}
        </span>
        {finished ? null : (
          <span
            aria-label={t("timeLeft")}
            className={`flex items-center gap-1.5 rounded-md px-2 py-1 font-mono text-sm tabular-nums ${warning ? "bg-danger-soft text-danger-fg" : "bg-surface-2"}`}
            dir="ltr"
          >
            <Clock aria-hidden className="size-4" />
            {remaining === null ? t("untimed") : digits(clock(remaining), locale)}
          </span>
        )}
      </div>
      {offline ? (
        <Alert tone="warning" className="mx-auto max-w-6xl rounded-none">
          {t("offlineBanner", { credit: digits(clock(credit), locale) })}
        </Alert>
      ) : null}
      {slow ? (
        <Alert tone="info" className="mx-auto flex max-w-6xl items-center gap-3 rounded-none">
          {t("slowSuggest")}
          <Button size="sm" variant="outline" onClick={() => setLowBandwidth(true)}>
            <Power aria-hidden /> {t("turnOn")}
          </Button>
        </Alert>
      ) : null}
      {locked ? (
        <Alert tone="danger" className="mx-auto max-w-6xl rounded-none">
          <Link href={`/a/${attempt.id}/locked`} className="underline">
            {t("save.locked")}
          </Link>
        </Alert>
      ) : null}
    </header>
  );
}
