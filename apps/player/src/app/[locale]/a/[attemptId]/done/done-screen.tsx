"use client";

import { ChartColumn } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { useAttempt } from "@/components/attempt-provider";
import { PlayerSignOut } from "@/components/player-sign-out";
import { digits } from "@/components/exam-chrome";

interface Result {
  status: string;
  provisional?: boolean;
  scaled?: number | null;
  level?: string | null;
  message?: string | null;
}

/** The receipt: attempt number, time and what to expect. The score of a closed-question exam arrives within a minute. */
export function DoneScreen({
  attemptId,
  mode,
  webUrl,
  submittedAt,
}: {
  attemptId: string;
  mode: string;
  webUrl: string;
  submittedAt?: string | null;
}) {
  const t = useTranslations("done");
  const locale = useLocale();
  const { net, sync } = useAttempt();
  const [result, setResult] = useState<Result | null>(null);
  useEffect(() => {
    if (mode === "employer") return; // the organisation sees an employer result; the candidate reads the level in Tavan
    let live = true;
    let tries = 0;
    const poll = async () => {
      try {
        const r = await net({ method: "GET", path: `/v1/attempts/${attemptId}/result` });
        if (live && r.status === 200) setResult(r.json as Result);
        if (
          live &&
          ((r.json as Result)?.status === "submitted" || (r.json as Result)?.status === "in_progress") &&
          tries++ < 20
        )
          setTimeout(poll, 3000);
      } catch {
        /* the page keeps its receipt */
      }
    };
    void poll();
    return () => {
      live = false;
    };
  }, [attemptId, mode, net]);
  const at = submittedAt ? Date.parse(submittedAt) : NaN;
  const when = Number.isFinite(at)
    ? new Intl.DateTimeFormat(locale === "fa" ? "fa-IR-u-ca-persian" : "en", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "Asia/Tehran",
      }).format(at)
    : null;
  const resultUrl = `${webUrl.replace(/\/$/, "")}${locale === "en" ? "/en" : ""}/me/attempts/${attemptId}`;
  return (
    <main id="main" className="mx-auto flex max-w-xl flex-col gap-4 px-4 py-12">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <p className="font-mono" dir="ltr">
        {t("receipt", { id: attemptId })}
      </p>
      {when && submittedAt ? (
        <p>
          <time dateTime={submittedAt}>{t("at", { when })}</time>
        </p>
      ) : null}
      {sync.pending > 0 ? <Alert tone="warning">{digits(sync.pending, locale)} …</Alert> : null}
      <p className="text-muted">{t("eta")}</p>
      {mode === "employer" ? <Alert tone="info">{t("employerNote")}</Alert> : null}
      {result?.provisional ? <Alert tone="warning">{t("provisional")}</Alert> : null}
      {result && result.scaled != null && !result.provisional ? (
        <p className="text-lg font-semibold">{t("score", { n: digits(Math.round(result.scaled), locale) })}</p>
      ) : result && result.status !== "scored" ? (
        <p>{t("workingOnIt")}</p>
      ) : null}
      {mode !== "employer" ? (
        <Button asChild>
          <a href={resultUrl} rel="noreferrer">
            <ChartColumn aria-hidden /> {t("toResults")}
          </a>
        </Button>
      ) : null}
      {sync.pending === 0 ? <PlayerSignOut fa={locale === "fa"} /> : null}
    </main>
  );
}
