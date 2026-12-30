import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { SectionTitle } from "@resana/ui/section-title";
import { getLocale, getTranslations } from "next-intl/server";
import { get, getOptional } from "@/lib/call";
import { formatter } from "@/lib/format";
import type { ReviewTask } from "@/lib/types";
import { CodeExcerpt } from "./code-excerpt";
import { AppealDecisionForm, ClaimButtons, EssayGradeForm, IntegrityDecisionForm } from "./review-forms";

interface Essay {
  item_id: string;
  body_md: string;
  rubric: { criteria: { id: string; title: string; max: number }[] } | null;
  answer: { text?: string } | string | null;
  grades: {
    id: string;
    source: string;
    total: number;
    criteria: { id: string; score: number }[];
    reviewer_id: string | null;
  }[];
}
interface Integrity {
  attempt_id: string;
  level: string;
  reasons: string[];
  signals: { type: string; value?: number; at?: string; detail?: unknown }[];
  similarity_matches: {
    item_id: string;
    score?: number;
    code?: string | null;
    other_code?: string | null;
    other_attempt_label?: string;
  }[];
  decisions: { id: string; decision: string; reason: string; final: boolean; at: string }[];
  candidate_statements: { id: string; text: string; at: string }[];
}

/** What a reviewer needs for one task: the rubric and answer, or the flag's evidence, with the decision form. */
export async function ReviewPanel({ taskId }: { taskId: string }) {
  const t = await getTranslations("review");
  const f = formatter(await getLocale());
  const task = await getOptional<ReviewTask & { questions?: Essay[]; meta?: Record<string, unknown> }>(
    `/v1/review-tasks/${taskId}`,
  );
  if (!task) {
    const errors = await getTranslations("errors");
    return <Alert tone="warning">{errors("notFoundBody")}</Alert>;
  }
  const open = task.status === "open" || task.status === "escalated" || task.status === "claimed";
  const attemptId = String((task as { attempt_id?: string }).attempt_id ?? "");
  return (
    <div className="flex flex-col gap-4">
      <ClaimButtons taskId={task.id} status={task.status} />
      {task.kind === "essay_grade"
        ? (task.questions ?? []).map((q) => (
            <section key={q.item_id} className="flex flex-col gap-3" aria-label={q.item_id}>
              <p className="font-medium">{q.body_md}</p>
              <div>
                <p className="text-sm text-muted">{t("answer")}</p>
                <p dir="auto" className="rounded-md bg-surface-2 p-3 text-sm">
                  {typeof q.answer === "string" ? q.answer : (q.answer?.text ?? "—")}
                </p>
              </div>
              {q.grades.map((g) => (
                <p key={g.id} className="text-sm">
                  <Badge tone={g.source === "ai_suggested" ? "ai" : "product"}>
                    {g.source === "ai_suggested" ? t("aiSuggested") : t("humanGrade")}
                  </Badge>{" "}
                  {f.number(g.total)}
                </p>
              ))}
              {open && q.rubric ? (
                <EssayGradeForm
                  attemptId={attemptId}
                  itemId={q.item_id}
                  criteria={q.rubric.criteria}
                  hasAi={q.grades.some((g) => g.source === "ai_suggested")}
                />
              ) : null}
            </section>
          ))
        : null}
      {task.kind === "integrity" ? await integrityEvidence({ attemptId: attemptId || task.subject_id, open }) : null}
      {task.kind === "appeal" && open ? <AppealDecisionForm appealId={task.subject_id} /> : null}
    </div>
  );
}

async function integrityEvidence({ attemptId, open }: { attemptId: string; open: boolean }) {
  const t = await getTranslations("review");
  const f = formatter(await getLocale());
  const report = await getOptional<Integrity>(`/v1/integrity-reports/${attemptId}`);
  if (!report) {
    const errors = await getTranslations("errors");
    return <Alert tone="warning">{errors("notFoundBody")}</Alert>;
  }
  return (
    <div className="flex flex-col gap-4">
      <Alert tone="info">{t("noEvidenceNote")}</Alert>
      <section aria-label={t("signals")}>
        <SectionTitle as="h3" className="mb-1 text-sm font-semibold">
          {t("signals")}
        </SectionTitle>
        <ul className="text-sm">
          {report.signals.map((s, i) => (
            <li key={i} className="flex justify-between border-b border-line py-1">
              <span>{t.has(`signalKinds.${s.type}`) ? t(`signalKinds.${s.type}`) : s.type}</span>
              <span className="text-muted">
                {s.value != null ? f.number(s.value) : ""} {s.at ? f.dateTime(s.at) : ""}
              </span>
            </li>
          ))}
        </ul>
      </section>
      {report.similarity_matches.length ? (
        <section aria-label={t("similarity")}>
          <SectionTitle as="h3" className="mb-1 text-sm font-semibold">
            {t("similarity")}
          </SectionTitle>
          {report.similarity_matches.map((m, i) => (
            <div key={i} className="mb-3 grid min-w-0 grid-cols-1 gap-2 md:grid-cols-2">
              {m.code ? <CodeExcerpt label={t("candidateCode", { n: f.digits(i + 1) })} code={m.code} /> : null}
              {m.other_code ? (
                <CodeExcerpt label={t("comparisonCode", { n: f.digits(i + 1) })} code={m.other_code} />
              ) : null}
            </div>
          ))}
        </section>
      ) : null}
      <section aria-label={t("statements")}>
        <SectionTitle as="h3" className="mb-1 text-sm font-semibold">
          {t("statements")}
        </SectionTitle>
        {report.candidate_statements.length ? (
          report.candidate_statements.map((s) => (
            <p key={s.id} dir="auto" className="rounded-md bg-surface-2 p-3 text-sm">
              {s.text}
            </p>
          ))
        ) : (
          <p className="text-sm text-muted">{t("noStatement")}</p>
        )}
      </section>
      {report.decisions.length ? (
        <section aria-label={t("decisions")}>
          <SectionTitle as="h3" className="mb-1 text-sm font-semibold">
            {t("decisions")}
          </SectionTitle>
          <ul className="text-sm">
            {report.decisions.map((d) => (
              <li key={d.id}>
                {t(`decision.${d.decision}` as never)} — {d.reason}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {open ? <IntegrityDecisionForm attemptId={attemptId} /> : null}
    </div>
  );
}

export { get };
