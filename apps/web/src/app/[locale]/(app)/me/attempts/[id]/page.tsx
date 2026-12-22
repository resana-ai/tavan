import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { Progress } from "@resana/ui/progress";
import { SectionTitle } from "@resana/ui/section-title";
import { SkeletonCards } from "@resana/ui/skeleton";
import { notFound } from "next/navigation";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { ScoreExplanation, type AttemptCounts } from "@/components/score-explanation";
import { Status } from "@/components/status";
import { get, getOptional } from "@/lib/call";
import { formatter } from "@/lib/format";
import { practiceAnswer } from "@/lib/locale";
import type { AttemptResult, AttemptRow, ItemFeedback, SectionBundle } from "@/lib/types";
import { AppealForm, ContinueForm, StatementForm } from "./attempt-forms";

type Props = { params: Promise<{ locale: string; id: string }> };

async function PracticeReview({ id, sections }: { id: string; sections: number }) {
  const locale = await getLocale();
  const t = await getTranslations("attempt");
  const bundles = await Promise.all(
    Array.from({ length: sections }, (_, n) => getOptional<SectionBundle>(`/v1/attempts/${id}/sections/${n}`)),
  );
  const items = bundles.flatMap((b) => b?.items.map((item) => ({ item, saved: b.saved[item.id] })) ?? []);
  const feedback = await Promise.all(
    items.map(({ item }) => getOptional<ItemFeedback>(`/v1/attempts/${id}/feedback/${item.id}`)),
  );
  if (!items.length) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("review")}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {items.map(({ item, saved }, i) => {
          const fb = feedback[i];
          const chosen = practiceAnswer(locale, saved?.answer, item.options);
          return (
            <section key={item.id} aria-label={`${item.n + 1}`} className="border-b border-line pb-4 last:border-0">
              <p className="font-medium">{item.body_md}</p>
              <p className="mt-2 text-sm">
                <span className="text-muted">{t("yourAnswer")}: </span>
                {chosen ?? t("noAnswer")}
              </p>
              {fb ? (
                <p className="mt-1 flex items-center gap-2 text-sm">
                  <Badge tone={fb.correct === 1 ? "success" : "danger"} dot>
                    {fb.correct === 1 ? t("correct") : t("wrong")}
                  </Badge>
                </p>
              ) : null}
              {fb?.explanation_md ? (
                <p className="mt-2 text-sm text-muted">
                  <span className="font-semibold">{t("explanation")}: </span>
                  {fb.explanation_md}
                </p>
              ) : null}
              {fb?.ai_feedback ? (
                <p className="mt-2 text-sm">
                  <Badge tone="ai">{fb.ai_label ?? t("aiSuggestion")}</Badge> {fb.ai_feedback}
                </p>
              ) : null}
            </section>
          );
        })}
      </CardContent>
    </Card>
  );
}

async function Detail({ id }: { id: string }) {
  const locale = await getLocale();
  const t = await getTranslations("attempt");
  const a = await getTranslations("attempts");
  const f = formatter(locale);
  const rows = await get<AttemptRow[]>("/v1/me/attempts");
  const row = rows.find((r) => r.id === id);
  if (!row) notFound();
  const live = row.status === "in_progress" || row.status === "paused";
  const [result, counts] = live
    ? [null, null]
    : await Promise.all([
        getOptional<AttemptResult>(`/v1/attempts/${id}/result`),
        getOptional<AttemptCounts & { sections: unknown[] }>(`/v1/attempts/${id}`),
      ]);
  const provisional = result?.provisional || result?.human_review_pending;
  const review = result?.integrity_level === "needs_review";
  return (
    <>
      <PageHeader
        title={row.title}
        breadcrumbs={[{ label: t("back"), href: "/me/attempts" }]}
        renderLink={(crumb, children) => <AppLink href={crumb.href}>{children}</AppLink>}
        meta={
          <div className="flex items-center gap-2">
            <Badge tone="neutral">{a(`mode.${row.mode}`)}</Badge>
            <Status value={row.status} />
            <span className="text-sm text-muted">{f.dateTime(row.started_at)}</span>
          </div>
        }
      />
      <div className="flex flex-col gap-6">
        {live ? (
          <Card>
            <CardContent className="pt-5">
              <ContinueForm attemptId={id} />
            </CardContent>
          </Card>
        ) : null}
        {result && !live ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("score")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <ScoreExplanation result={result} counts={counts} />
              {result.scaled != null && !provisional ? (
                <>
                  <p className="text-4xl font-bold tabular">
                    {f.number(Math.round(result.scaled))}
                    <span className="text-lg text-muted"> / {f.number(100)}</span>
                  </p>
                  {result.interval ? (
                    <p className="text-sm text-muted">
                      {t("interval", {
                        low: f.number(Math.round(result.interval[0] ?? 0)),
                        high: f.number(Math.round(result.interval[1] ?? 0)),
                      })}
                    </p>
                  ) : null}
                </>
              ) : null}
              {result.level && !provisional ? (
                <p className="text-sm">
                  <span className="text-muted">{t("level")}: </span>
                  <Status value={result.level} />
                </p>
              ) : null}
              {result.passed != null && !provisional ? (
                <Alert tone={result.passed ? "success" : "info"}>{result.passed ? t("passed") : t("notPassed")}</Alert>
              ) : null}
              {result.message && result.status === "voided" ? (
                <p className="text-sm text-muted">{result.message}</p>
              ) : null}
              {result.sections?.length && !provisional ? (
                <div>
                  <SectionTitle className="mb-2 text-sm font-semibold">{t("sections")}</SectionTitle>
                  <ul className="flex flex-col gap-2">
                    {result.sections.map((s, i) => (
                      <li key={s.id ?? s.name ?? i}>
                        <Progress
                          value={s.scaled ?? 0}
                          label={s.name ?? s.id ?? ""}
                          valueText={s.scaled == null ? "—" : f.number(Math.round(s.scaled))}
                        />
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </CardContent>
          </Card>
        ) : null}
        {review ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("integrityTitle")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <p className="text-sm text-muted">{t("integrityBody")}</p>
              <StatementForm attemptId={id} />
            </CardContent>
          </Card>
        ) : null}
        {row.mode === "practice" && !live ? (
          <Suspense fallback={<SkeletonCards count={1} label="…" />}>
            <PracticeReview id={id} sections={Math.max(1, counts?.sections.length ?? 1)} />
          </Suspense>
        ) : null}
        {row.mode !== "practice" && !live ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("appealTitle")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <p className="text-sm text-muted">{t("appealBody")}</p>
              <AppealForm attemptId={id} />
            </CardContent>
          </Card>
        ) : null}
      </div>
    </>
  );
}

export default async function AttemptPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  return (
    <Suspense fallback={<SkeletonCards count={2} label="…" />}>
      <Detail id={id} />
    </Suspense>
  );
}
