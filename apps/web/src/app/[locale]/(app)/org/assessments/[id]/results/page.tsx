import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Download } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { filtered, listQuery, ListFilters } from "@/components/list-filters-server";
import { Guard } from "@/components/forbidden";
import { Pager } from "@/components/pager";
import { Status } from "@/components/status";
import { BRAND_ID } from "@/lib/constants";
import { type Page, get } from "@/lib/call";
import { formatter } from "@/lib/format";
import type { ResultRow } from "@/lib/types";
import { Compare } from "./compare";

type Search = Record<string, string | string[] | undefined>;
type Props = { params: Promise<{ locale: string; id: string }>; searchParams: Promise<Search> };

async function Results({ id, search }: { id: string; search: Promise<Search> }) {
  const query = await search;
  const t = await getTranslations("assessments.results");
  const c = await getTranslations("common");
  const f = formatter(await getLocale());
  const page = await get<Page<ResultRow> & { total: number }>(`/v1/assessments/${id}/results`, {
    ...listQuery(query, ["q", "sort", "status", "cursor"]),
    limit: 50,
  });
  const fa = f.locale === "fa";
  const s = await getTranslations("status");
  const list =
    page.items.length === 0 ? (
      <Card>
        <EmptyState art="chart" product={BRAND_ID} locale={f.locale} title={t("empty")} description={t("emptyBody")} />
      </Card>
    ) : (
      <Compare
        key={JSON.stringify([id, page.items.map((row) => [row.attempt_id, row.scaled])])}
        assessmentId={id}
        rows={page.items.filter((r) => r.scaled != null).map((r) => ({ id: r.attempt_id, name: r.candidate }))}
      >
        <Card>
          <Table>
            <THead>
              <TR>
                <TH>{t("candidate")}</TH>
                <TH>{t("score")}</TH>
                <TH>{t("range")}</TH>
                <TH>{t("integrity")}</TH>
                <TH>{t("time")}</TH>
                <TH> </TH>
              </TR>
            </THead>
            <TBody>
              {page.items.map((r) => (
                <TR key={r.attempt_id}>
                  <TD mobileLabel={t("candidate")}>
                    <span className="font-medium">{r.candidate}</span>
                    {r.external_ref ? (
                      <span className="ms-2 text-xs text-muted" dir="ltr">
                        {r.external_ref}
                      </span>
                    ) : null}
                    <div className="mt-1 flex flex-wrap gap-1">
                      {r.sections.map((s) => (
                        <Badge key={s.id} tone={s.below_expectation ? "warning" : "neutral"}>
                          {s.title}: {s.scaled == null ? "—" : f.number(Math.round(s.scaled))}
                          {s.below_expectation ? ` · ${t("belowExpectation")}` : ""}
                        </Badge>
                      ))}
                    </div>
                  </TD>
                  <TD mobileLabel={t("score")}>
                    {r.scaled == null ? (
                      <Status value={r.status} />
                    ) : (
                      <span className="flex flex-col">
                        <span className="font-semibold tabular">{f.number(Math.round(r.scaled))}</span>
                        {r.calibrated === false ? (
                          <span className="text-xs text-muted">{t("uncalibrated")}</span>
                        ) : null}
                      </span>
                    )}
                  </TD>
                  <TD mobileLabel={t("range")}>
                    {r.interval
                      ? `${f.number(Math.round(r.interval[0] ?? 0))}–${f.number(Math.round(r.interval[1] ?? 0))}`
                      : "—"}
                  </TD>
                  <TD mobileLabel={t("integrity")}>
                    {r.code_pending ? (
                      <Badge tone="warning">{t("codePending")}</Badge>
                    ) : r.human_review_pending ? (
                      <Badge tone="warning">{t("pending")}</Badge>
                    ) : (
                      <Status value={r.integrity ?? "clear"} />
                    )}
                  </TD>
                  <TD mobileLabel={t("time")}>
                    {r.time_spent_s == null ? "—" : t("minutes", { n: f.digits(Math.round(r.time_spent_s / 60)) })}
                  </TD>
                  <TD mobileLabel={null}>
                    <AppLink href={`/org/attempts/${r.attempt_id}`} className="text-product-fg hover:underline">
                      {t("report")}
                    </AppLink>
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </Card>
      </Compare>
    );
  return (
    <>
      {page.items.length === 0 && !filtered(query) ? (
        list
      ) : (
        <ListFilters
          fa={fa}
          title={fa ? "جست‌وجوی نتیجه‌ها" : "Find a result"}
          search={fa ? "نام داوطلب یا شناسه" : "Candidate or reference"}
          selects={[
            {
              name: "status",
              label: c("status"),
              options: ["in_progress", "submitted", "scored"].map((v) => ({ value: v, label: s.has(v) ? s(v) : v })),
            },
          ]}
          sorts={[
            { value: "score", label: t("sort.score") },
            { value: "time", label: t("sort.time") },
            { value: "recent", label: t("sort.recent") },
          ]}
          total={page.total}
        >
          {list}
        </ListFilters>
      )}
      <Pager path={`/org/assessments/${id}/results`} params={query} next={page.next_cursor} />
      <p className="mt-2 text-xs text-muted">{c("none")}</p>
    </>
  );
}

export default async function ResultsPage({ params, searchParams }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("assessments.results");
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        actions={
          <>
            <Button asChild variant="outline">
              <a href={`/api/org/assessments/${id}/export?format=csv`}>
                <Download aria-hidden />
                {t("exportCsv")}
              </a>
            </Button>
            <Button asChild variant="outline">
              <a href={`/api/org/assessments/${id}/export?format=xlsx`}>
                <Download aria-hidden />
                {t("exportXlsx")}
              </a>
            </Button>
          </>
        }
      />
      <Suspense fallback={<SkeletonCards count={3} label="…" />}>
        <Guard need="results">
          <Results id={id} search={searchParams} />
        </Guard>
      </Suspense>
    </>
  );
}
