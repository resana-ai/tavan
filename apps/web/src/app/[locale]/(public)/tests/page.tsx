import { ProductFigure } from "@/components/product-figure";
import { filtered, listQuery, ListFilters } from "@/components/list-filters-server";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { AssessmentPlanner } from "@/components/workbench";
import { Pager } from "@/components/pager";
import { PublicShell } from "@/components/public-shell";
import { BRAND_ID } from "@/lib/constants";
import { type Page, get } from "@/lib/call";
import { formatter } from "@/lib/format";
import { pick } from "@/lib/locale";
import type { RoleTemplate, TestSummary } from "@/lib/types";

type Search = Record<string, string | string[] | undefined>;
type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Search> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "catalog" });
  return { title: t("title"), description: t("description") };
}

async function Tests({ search }: { search: Promise<Search> }) {
  const query = await search;
  const locale = await getLocale();
  const t = await getTranslations("catalog");
  const s = await getTranslations("status");
  const f = formatter(locale);
  const fa = locale !== "en";
  const page = await get<Page<TestSummary> & { total: number }>(
    "/v1/tests",
    { ...listQuery(query), limit: 24 },
    { anonymous: true },
  );
  return (
    <>
      <AssessmentPlanner key={JSON.stringify(query)} tests={page.items} fa={locale === "fa"} />
      {page.items.length === 0 && !filtered(query) ? (
        <Card>
          <EmptyState
            art="search"
            product={BRAND_ID}
            locale={f.locale}
            title={t("empty")}
            description={t("emptyBody")}
          />
        </Card>
      ) : (
        <ListFilters
          fa={fa}
          title={fa ? "جست‌وجوی آزمون‌ها" : "Find a test"}
          search={t("search")}
          selects={[
            {
              name: "level",
              label: fa ? "سطح" : "Level",
              options: ["basic", "intermediate", "advanced"].map((v) => ({ value: v, label: s(v) })),
            },
            {
              name: "lang",
              label: fa ? "زبان" : "Language",
              options: [
                { value: "fa", label: "فارسی" },
                { value: "en", label: "English" },
              ],
            },
            {
              name: "coding",
              label: fa ? "برنامه‌نویسی" : "Coding",
              options: [
                { value: "true", label: t("coding") },
                { value: "false", label: t("noCoding") },
              ],
            },
            {
              name: "max_minutes",
              label: fa ? "حداکثر دقیقه" : "Max minutes",
              options: [15, 20, 30, 45, 60].map((n) => ({ value: String(n), label: f.digits(n) })),
            },
          ]}
          maximum={{ name: "max_price", label: fa ? "سقف هزینهٔ نشان به تومان" : "Max badge fee (toman)" }}
          sorts={[
            { value: "-created", label: fa ? "تازه‌ترها" : "Newest first" },
            { value: "title", label: fa ? "عنوان" : "Title" },
            { value: "minutes", label: fa ? "کوتاه‌ترها" : "Shortest first" },
            { value: "price", label: fa ? "کمترین هزینه" : "Lowest fee" },
            { value: "-price", label: fa ? "بیشترین هزینه" : "Highest fee" },
          ]}
          total={page.total}
        >
          <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {page.items.map((test) => (
              <li key={test.id}>
                <AppLink href={`/tests/${test.slug}`} className="block h-full">
                  <Card interactive className="h-full">
                    <CardHeader>
                      <CardTitle>{pick(locale, test as never, "title")}</CardTitle>
                    </CardHeader>
                    <CardContent className="flex flex-col gap-3">
                      <p className="line-clamp-2 text-sm text-muted">{pick(locale, test as never, "summary")}</p>
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone="product">{s(test.level)}</Badge>
                        <Badge tone="neutral">
                          {f.digits(test.duration_min)} {t("duration")}
                        </Badge>
                        {test.has_coding ? <Badge tone="info">{t("coding")}</Badge> : null}
                        {test.is_new ? <Badge tone="success">{t("isNew")}</Badge> : null}
                      </div>
                      <p className="text-xs text-muted">
                        {t("price")}: {test.price_display}
                      </p>
                    </CardContent>
                  </Card>
                </AppLink>
              </li>
            ))}
          </ul>
        </ListFilters>
      )}
      <Pager path="/tests" params={query} next={page.next_cursor} />
    </>
  );
}

async function Roles() {
  const locale = await getLocale();
  const t = await getTranslations("catalog");
  const page = await get<Page<RoleTemplate>>("/v1/role-templates", { limit: 10 }, { anonymous: true }).catch(
    () => null,
  );
  if (!page?.items.length) return null;
  return (
    <section aria-labelledby="roles" className="mt-10">
      <SectionTitle id="roles" className="mb-1 text-lg font-bold">
        {t("rolesTitle")}
      </SectionTitle>
      <p className="mb-3 text-sm text-muted">{t("rolesBody")}</p>
      <ul className="grid gap-3 md:grid-cols-2">
        {page.items.map((role) => (
          <li key={role.id} className="rounded-card border border-line bg-surface p-4">
            <p className="font-semibold">{pick(locale, role as never, "title")}</p>
            <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-sm">
              {role.components.map((c) => (
                <AppLink key={c.slug} href={`/tests/${c.slug}`} className="text-product-fg hover:underline">
                  {c.slug}
                </AppLink>
              ))}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default async function TestsPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("catalog");
  return (
    <PublicShell path="/tests">
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/me/attempts", "/me/badges"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={6} label="…" />}>
        <Tests search={searchParams} />
      </Suspense>
      <Suspense fallback={null}>
        <Roles />
      </Suspense>
    </PublicShell>
  );
}
