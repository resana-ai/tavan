import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { FilterBar } from "@/components/filter-bar";
import { param } from "@/components/pager";
import { Status } from "@/components/status";
import { BRAND_ID } from "@/lib/constants";
import { get } from "@/lib/call";
import { formatter } from "@/lib/format";
import type { AttemptRow } from "@/lib/types";

type Search = Record<string, string | string[] | undefined>;
type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Search> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "attempts" });
  return { title: t("title") };
}

async function Attempts({ search }: { search: Promise<Search> }) {
  const query = await search;
  const t = await getTranslations("attempts");
  const f = formatter(await getLocale());
  const rows = await get<AttemptRow[]>("/v1/me/attempts", { mode: param(query, "mode") });
  return (
    <>
      <FilterBar
        selects={[
          {
            name: "mode",
            label: t("allModes"),
            options: ["practice", "badge_exam", "employer"].map((v) => ({ value: v, label: t(`mode.${v}`) })),
          },
        ]}
      />
      <Card>
        {rows.length === 0 ? (
          <EmptyState art="search" product={BRAND_ID} locale={f.locale} title={t("empty")} />
        ) : (
          <Table>
            <THead>
              <TR>
                <TH>{t("colTitle")}</TH>
                <TH>{t("colMode")}</TH>
                <TH>{t("colScore")}</TH>
                <TH>{t("colStarted")}</TH>
              </TR>
            </THead>
            <TBody>
              {rows.map((row) => (
                <TR key={row.id}>
                  <TD mobileLabel={t("colTitle")}>
                    <AppLink href={`/me/attempts/${row.id}`} className="font-medium hover:underline">
                      {row.title}
                    </AppLink>
                  </TD>
                  <TD mobileLabel={t("colMode")}>
                    <Badge tone="neutral">{t(`mode.${row.mode}`)}</Badge>
                  </TD>
                  <TD mobileLabel={t("colScore")}>
                    {row.scaled == null ? (
                      <Status value={row.status} />
                    ) : (
                      <span className="flex items-center gap-2">
                        {f.number(Math.round(row.scaled))}
                        {row.provisional ? <Badge tone="warning">{t("provisional")}</Badge> : null}
                      </span>
                    )}
                  </TD>
                  <TD mobileLabel={t("colStarted")}>{f.dateTime(row.started_at)}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Card>
    </>
  );
}

export default async function AttemptsPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("attempts");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/tests", "/me/progress"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={3} label="…" />}>
        <Attempts search={searchParams} />
      </Suspense>
    </>
  );
}
