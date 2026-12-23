import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { listQuery, ListFilters } from "@/components/list-filters-server";
import { Guard } from "@/components/forbidden";
import { Pager } from "@/components/pager";
import { Status } from "@/components/status";
import { BRAND_ID } from "@/lib/constants";
import { type Page, get, getOptional } from "@/lib/call";
import { allChoices } from "@/lib/choice-pages";
import { formatter } from "@/lib/format";
import type { OrgItem } from "@/lib/types";
import { ImportForm, ItemActions, ItemForm, AiDraftForm } from "./item-forms";

type Search = Record<string, string | string[] | undefined>;
type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Search> };

async function Items({ search }: { search: Promise<Search> }) {
  const query = await search;
  const t = await getTranslations("items");
  const f = formatter(await getLocale());
  const fa = f.locale === "fa";
  const s = await getTranslations("status");
  const page = await get<Page<OrgItem> & { total: number }>("/v1/items", listQuery(query));
  const settings = await getOptional<{ self_review_allowed: boolean }>("/v1/org/settings");
  const drafts = await allChoices((cursor) =>
    getOptional<Page<{ id: string; title: string }>>("/v1/assessments", { status: "draft", limit: 50, cursor }),
  );
  return (
    <div className="flex flex-col gap-6">
      <ItemForm />
      <div className="flex flex-wrap items-end justify-between gap-4">
        <ImportForm />
      </div>
      {drafts.length ? <AiDraftForm assessments={drafts} /> : null}
      <ListFilters
        fa={fa}
        title={fa ? "جست‌وجوی سؤال‌ها" : "Find a question"}
        search={fa ? "متن سؤال یا مهارت" : "Question text or skill"}
        total={page.total}
        sorts={[
          { value: "-created", label: fa ? "تازه‌ترها" : "Newest first" },
          { value: "created", label: fa ? "قدیمی‌ترها" : "Oldest first" },
        ]}
        selects={[
          {
            name: "status",
            label: fa ? "وضعیت" : "Status",
            options: ["draft", "in_review", "pilot", "active", "retired"].map((v) => ({
              value: v,
              label: s.has(v) ? s(v) : v,
            })),
          },
          {
            name: "type",
            label: t("colType"),
            options: ["mcq_single", "mcq_multi", "numeric", "short", "essay"].map((v) => ({
              value: v,
              label: t(`type.${v}`),
            })),
          },
        ]}
      >
        <Card>
          {page.items.length === 0 ? (
            <EmptyState
              art="document"
              product={BRAND_ID}
              locale={f.locale}
              title={t("empty")}
              description={t("emptyBody")}
            />
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>{t("colBody")}</TH>
                  <TH>{t("colType")}</TH>
                  <TH>#</TH>
                  <TH> </TH>
                </TR>
              </THead>
              <TBody>
                {page.items.map((item) => (
                  <TR key={item.id}>
                    <TD mobileLabel={t("colBody")}>
                      <span className="line-clamp-2" dir="auto">
                        {item.body_md}
                      </span>
                      <div className="mt-1 flex gap-1">
                        <Status value={item.status} />
                        {item.origin === "ai_drafted" ? <Badge tone="ai">{t("origin.ai_drafted")}</Badge> : null}
                      </div>
                    </TD>
                    <TD mobileLabel={t("colType")}>{t(`type.${item.type}` as never)}</TD>
                    <TD mobileLabel="#">{f.digits(item.version)}</TD>
                    <TD mobileLabel={null}>
                      <ItemActions
                        id={item.id}
                        status={item.status}
                        selfReview={Boolean(settings?.self_review_allowed)}
                      />
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </Card>
        <Pager path="/org/items" params={query} next={page.next_cursor} />
      </ListFilters>
    </div>
  );
}

export default async function ItemsPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("items");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/org/assessments", "/org/assessments/new"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={3} label="…" />}>
        <Guard need="author">
          <Items search={searchParams} />
        </Guard>
      </Suspense>
    </>
  );
}
