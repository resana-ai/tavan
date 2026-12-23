import { Alert } from "@resana/ui/alert";
import { getLocale, getTranslations } from "next-intl/server";
import { formatter } from "@/lib/format";
import type { AttemptResult } from "@/lib/types";

export interface AttemptCounts {
  answered?: number;
  total_items?: number;
}

export async function ScoreExplanation({ result, counts }: { result: AttemptResult; counts?: AttemptCounts | null }) {
  const t = await getTranslations("attempt");
  const locale = await getLocale();
  const f = formatter(locale);
  const pending = result.provisional || result.human_review_pending;
  const total = counts?.total_items ?? result.practice?.total;
  const answered = counts?.answered ?? result.practice?.answered;
  const cut = result.cut_basis === "panel" || result.cut_basis === "start" ? result.cut_basis : null;
  const note = locale === "en" ? result.cut_note_en : result.cut_note_fa;
  const rule = result.practice
    ? t("practiceRule")
    : result.scaled == null
      ? result.level
        ? t("levelOnly")
        : null
      : result.calibrated === true
        ? t("calibratedRule")
        : result.calibrated === false
          ? t("weightedRule")
          : null;
  if (result.status === "voided") return null;
  return (
    <section aria-labelledby="score-details" className="space-y-2 text-sm">
      <h3 id="score-details" className="font-semibold">
        {t("scoreDetails")}
      </h3>
      {answered != null && total != null && total >= answered && answered >= 0 ? (
        <p className="tabular">
          {t("answerCounts", {
            answered: f.number(answered),
            total: f.number(total),
            missing: f.number(total - answered),
          })}
        </p>
      ) : null}
      {pending ? (
        <Alert tone="warning" title={t("provisionalTitle")}>
          {t("provisionalBody")}
        </Alert>
      ) : result.status === "scored" ? (
        <>
          {rule ? <p className="text-muted">{rule}</p> : null}
          {cut && result.passed != null ? (
            <Alert
              tone={cut === "panel" ? "info" : "warning"}
              title={cut === "panel" ? t("expertCut") : t("startingCut")}
            >
              {note}
            </Alert>
          ) : null}
        </>
      ) : (
        <p role="status">{t("awaitingGrade")}</p>
      )}
    </section>
  );
}
