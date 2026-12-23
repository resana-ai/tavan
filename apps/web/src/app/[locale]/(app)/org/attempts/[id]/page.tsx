import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { Progress } from "@resana/ui/progress";
import { SkeletonCards } from "@resana/ui/skeleton";
import { notFound } from "next/navigation";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { Guard } from "@/components/forbidden";
import { Status } from "@/components/status";
import { get } from "@/lib/call";
import { formatter } from "@/lib/format";
import type { Report } from "@/lib/types";

type Props = {
  params: Promise<{ locale: string; id: string }>;
  searchParams: Promise<{ kadr_application?: string | string[] }>;
};

async function ReportView({ id, application }: { id: string; application?: string }) {
  const t = await getTranslations("assessments.report");
  const f = formatter(await getLocale());
  const r = await get<Report>(`/v1/attempts/${id}/report`, { kadr_application: application });
  return (
    <>
      <PageHeader
        title={r.candidate}
        description={r.assessment_title}
        breadcrumbs={[{ label: t("back"), href: `/org/assessments/${r.assessment_id}/results` }]}
        renderLink={(crumb, children) => <AppLink href={crumb.href}>{children}</AppLink>}
        meta={
          <div className="flex flex-wrap items-center gap-2">
            <Status value={r.status} />
            {r.external_ref ? (
              <Badge tone="outline" dir="ltr">
                {r.external_ref}
              </Badge>
            ) : null}
            {r.revision ? <Badge tone="neutral">{t("revision", { n: f.digits(r.revision) })}</Badge> : null}
          </div>
        }
      />
      <div className="flex flex-col gap-6">
        <Card>
          <CardHeader>
            <CardTitle>{t("overall")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <p className="text-4xl font-bold tabular">{r.scaled == null ? "—" : f.number(Math.round(r.scaled))}</p>
            {r.interval ? (
              <p className="text-sm text-muted">
                {f.number(Math.round(r.interval[0] ?? 0))}–{f.number(Math.round(r.interval[1] ?? 0))}
              </p>
            ) : null}
            {r.code_pending ? <Alert tone="info">{t("codePending")}</Alert> : null}
            <p className="text-sm text-muted">
              {t("dates")}: {r.dates.jalali}
            </p>
            <ul className="flex flex-col gap-2" aria-label={t("sections")}>
              {r.sections.map((s) => (
                <li key={s.id}>
                  <Progress
                    value={s.scaled ?? 0}
                    label={s.title}
                    valueText={s.scaled == null ? "—" : f.number(Math.round(s.scaled))}
                  />
                </li>
              ))}
            </ul>
            <p className="text-xs text-muted">{t("decisionNote")}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("integrity")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            {r.human_review_pending ? (
              <Alert tone="warning">{r.integrity_label}</Alert>
            ) : (
              <Status value={r.integrity ?? "clear"} />
            )}
            <p className="text-xs text-muted">{t("integrityNote")}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("own")}</CardTitle>
          </CardHeader>
          <CardContent>
            {r.own_questions.length === 0 ? (
              <p className="text-sm text-muted">{t("noOwn")}</p>
            ) : (
              <ul className="flex flex-col gap-4">
                {r.own_questions.map((q) => (
                  <li key={q.item_id}>
                    <p className="font-medium">{q.body_md}</p>
                    <p className="mt-1 text-sm">
                      <span className="text-muted">{t("candidateAnswer")}: </span>
                      <span dir="auto">{typeof q.answer === "string" ? q.answer : JSON.stringify(q.answer)}</span>
                    </p>
                    {q.code ? (
                      <pre dir="ltr" className="mt-2 overflow-x-auto rounded-md bg-surface-2 p-3 text-xs">
                        {q.code}
                      </pre>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}

export default async function AttemptReportPage({ params, searchParams }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const ref = (await searchParams).kadr_application;
  if (ref !== undefined && (typeof ref !== "string" || !/^app_[0-9A-HJKMNP-TV-Z]{26}$/.test(ref))) notFound();
  return (
    <Suspense fallback={<SkeletonCards count={3} label="…" />}>
      <Guard need="results">
        <ReportView id={id} application={ref} />
      </Guard>
    </Suspense>
  );
}
