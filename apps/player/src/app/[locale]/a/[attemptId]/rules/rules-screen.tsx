"use client";

import { Play } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { CheckboxField } from "@resana/ui/checkbox";
import { NativeSelect } from "@resana/ui/select";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { useAttempt } from "@/components/attempt-provider";
import { digits } from "@/components/exam-chrome";
import { useRouter } from "@/i18n/navigation";
import { requestAccommodation } from "@/lib/start-actions";

export function RulesScreen({ attemptId }: { attemptId: string }) {
  const t = useTranslations("rules");
  const l = useTranslations("landing");
  const locale = useLocale();
  const router = useRouter();
  const { attempt } = useAttempt();
  const [agree, setAgree] = useState(false);
  const [type, setType] = useState("extra_time_25");
  const [sent, setSent] = useState(false);
  const [failed, setFailed] = useState(false);
  const [pending, start] = useTransition();
  const started = (attempt.answered ?? 0) > 0;
  const minutes =
    attempt.sections.reduce((n, s) => n + (s.minutes ?? 0), 0) ||
    (attempt.time_remaining_s ? Math.round(attempt.time_remaining_s / 60) : 0);
  return (
    <main id="main" className="mx-auto flex max-w-2xl flex-col gap-5 px-4 py-10">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      {started ? <Alert tone="info">{t("resumeNote")}</Alert> : null}
      <ul className="flex list-inside list-disc flex-col gap-2 leading-7">
        {minutes ? <li>{t("time", { n: digits(minutes, locale) })}</li> : null}
        <li>{t("outage")}</li>
        <li>{t("navigation")}</li>
        {attempt.tools?.calculator ? <li>{t("calculator")}</li> : null}
        <li>{t("scratch")}</li>
        <li>
          {t("ai")} {attempt.ai_policy && l.has(`ai.${attempt.ai_policy}`) ? l(`ai.${attempt.ai_policy}`) : "—"}
        </li>
        <li>
          {t("signals")}{" "}
          {(attempt.signals ?? [])
            .map((s) => (l.has(`signal.${s}`) ? l(`signal.${s}`) : s))
            .join(locale === "fa" ? "، " : ", ")}
        </li>
      </ul>
      {!started && attempt.mode !== "practice" ? (
        <details className="rounded-md border border-line p-3">
          <summary className="cursor-pointer font-medium">{t("accommodation")}</summary>
          <div className="mt-3 flex flex-col gap-3">
            <p className="text-sm text-muted">{t("accommodationHint")}</p>
            <NativeSelect
              disabled={pending || sent}
              value={type}
              aria-label={t("accommodationType")}
              onChange={(e) => setType(e.target.value)}
            >
              {["extra_time_25", "extra_time_50", "breaks"].map((k) => (
                <option key={k} value={k}>
                  {t(`accType.${k}`)}
                </option>
              ))}
            </NativeSelect>
            <div>
              <Button
                variant="outline"
                size="sm"
                loading={pending}
                disabled={sent}
                onClick={() =>
                  start(async () => {
                    setFailed(false);
                    try {
                      if (await requestAccommodation(attemptId, type)) setSent(true);
                      else setFailed(true);
                    } catch {
                      setFailed(true);
                    }
                  })
                }
              >
                {t("accSend")}
              </Button>
            </div>
            {failed ? <Alert tone="warning">{t("accFailed")}</Alert> : null}
            {sent ? <Alert tone="success">{t("accSent")}</Alert> : null}
          </div>
        </details>
      ) : null}
      <CheckboxField label={t("agree")} checked={agree} onCheckedChange={(v) => setAgree(v === true)} />
      <div>
        <Button disabled={!agree} onClick={() => router.push(`/a/${attemptId}/s/0/q/0` as never)}>
          <Play aria-hidden /> {t("begin")}
        </Button>
      </div>
    </main>
  );
}
