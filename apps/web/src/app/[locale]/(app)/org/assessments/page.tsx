import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { filtered, listQuery, ListFilters } from "@/components/list-filters-server";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { PanelsTopLeft, Plus } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { Guard } from "@/components/forbidden";
import { Pager } from "@/components/pager";
import { Status } from "@/components/status";
import { BRAND_ID } from "@/lib/constants";
import { type Page, get } from "@/lib/call";
import { formatter } from "@/lib/format";
import type { Assessment } from "@/lib/types";

type Search = Record<string, string | string[] | undefined>;
type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Search> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "assessments" });
  return { title: t("title") };
}

async function List({ search }: { search: Promise<Search> }) {
  const query = await search;
  const t = await getTranslations("assessments");
  const s = await getTranslations("status");
  const c = await getTranslations("common");
  const f = formatter(await getLocale());
  const fa = f.locale === "fa";
  const page = await get<Page<Assessment> & { total: number }>("/v1/assessments", listQuery(query));
  return (
    <>
      <Card>
        {page.items.length === 0 && !filtered(query) ? (
          <EmptyState
            art="document"
            product={BRAND_ID}
            locale={f.locale}
            title={t("empty")}
            description={t("emptyBody")}
            actions={
              <Button asChild>
                <AppLink href="/org/assessments/new">{t("new")}</AppLink>
              </Button>
            }
          />
        ) : (
          <div className="p-3">
            <ListFilters
              fa={fa}
              title={fa ? "جست‌وجوی آزمون‌ها" : "Find an assessment"}
              search={t("search")}
              selects={[
                {
                  name: "status",
                  label: c("status"),
                  options: ["draft", "active", "archived"].map((v) => ({ value: v, label: s(v) })),
                },
                {
                  name: "coding",
                  label: fa ? "تمرین برنامه‌نویسی" : "Coding",
                  options: [
                    { value: "true", label: fa ? "دارد" : "Included" },
                    { value: "false", label: fa ? "ندارد" : "None" },
                  ],
                },
              ]}
              maximum={{ name: "max_minutes", label: fa ? "حداکثر دقیقه" : "Max minutes" }}
              sorts={[
                { value: "-created", label: fa ? "تازه‌ترها" : "Newest first" },
                { value: "created", label: fa ? "قدیمی‌ترها" : "Oldest first" },
                { value: "title", label: fa ? "عنوان" : "Title" },
                { value: "minutes", label: fa ? "کوتاه‌ترها" : "Shortest first" },
                { value: "-minutes", label: fa ? "طولانی‌ترها" : "Longest first" },
              ]}
              total={page.total}
            >
              <Table aria-label={t("title")}>
                <THead>
                  <TR>
                    <TH>{t("colTitle")}</TH>
                    <TH>{c("status")}</TH>
                    <TH>{t("colMinutes")}</TH>
                    <TH>{t("colComponents")}</TH>
                    <TH>{t("colUpdated")}</TH>
                  </TR>
                </THead>
                <TBody>
                  {page.items.map((a) => (
                    <TR key={a.id}>
                      <TD mobileLabel={t("colTitle")}>
                        <AppLink
                          href={`/org/assessments/${a.id}`}
                          className="font-medium hover:underline max-sm:inline-flex max-sm:min-h-11 max-sm:min-w-11 max-sm:items-center"
                        >
                          {a.title}
                        </AppLink>
                      </TD>
                      <TD mobileLabel={c("status")}>
                        <Status value={a.status} />
                      </TD>
                      <TD mobileLabel={t("colMinutes")}>{f.digits(a.total_minutes)}</TD>
                      <TD mobileLabel={t("colComponents")}>
                        <Badge tone="neutral">{f.number(a.components.length)}</Badge>
                      </TD>
                      <TD mobileLabel={t("colUpdated")}>{f.date(a.updated_at)}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            </ListFilters>
          </div>
        )}
      </Card>
      <Pager path="/org/assessments" params={query} next={page.next_cursor} />
    </>
  );
}

export default async function AssessmentsPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("assessments");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader
          title={t("title")}
          description={t("description")}
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" asChild>
                <AppLink href="/org/assessments/plan">
                  <PanelsTopLeft aria-hidden />
                  {locale === "en" ? "Compare plans" : "مقایسه طرح‌ها"}
                </AppLink>
              </Button>
              <Button asChild>
                <AppLink href="/org/assessments/new">
                  <Plus aria-hidden />
                  {t("new")}
                </AppLink>
              </Button>
            </div>
          }
        />
        <ProductFigure panel links={["/org/assessments/plan", "/org/items"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={3} label="…" />}>
        <Guard need="recruiter">
          <List search={searchParams} />
        </Guard>
      </Suspense>
    </>
  );
}
