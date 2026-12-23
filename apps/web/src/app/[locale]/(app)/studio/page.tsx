import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { BookOpenCheck } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { listQuery, ListFilters } from "@/components/list-filters-server";
import { Pager } from "@/components/pager";
import { Guard } from "@/components/forbidden";
import { Status } from "@/components/status";
import { type Page, get, getOptional } from "@/lib/call";
import { formatter } from "@/lib/format";
import { pick } from "@/lib/locale";
import { CalibrationButtons } from "./forms";

type Search = Record<string, string | string[] | undefined>;
type Props = { params: Promise<{ locale: string }>; searchParams: Promise<Search> };
interface OpsTest {
  id: string;
  slug: string;
  title_fa: string;
  title_en: string;
  status: string;
  current_version: number;
  cut_score: number | null;
  cut_basis: "start" | "panel";
  cut_note_en: string;
  cut_note_fa: string;
  calibrated_attempts: number;
}
interface Proposal {
  item_id: string;
  a?: number;
  b?: number;
  n?: number;
  proposal: string;
  reason?: string;
}

async function Studio({ search }: { search: Promise<Search> }) {
  const query = await search;
  const locale = await getLocale();
  const t = await getTranslations("ops.studio");
  const f = formatter(locale);
  const fa = locale === "fa";
  const status = await getTranslations("status");
  const [tests, calibration, leaks] = await Promise.all([
    get<Page<OpsTest> & { total: number }>("/v1/ops/tests", listQuery(query, ["q", "sort", "status", "cursor"])),
    getOptional<Proposal[]>("/v1/ops/calibration"),
    getOptional<{ id?: string; item_id?: string; note?: string }[]>("/v1/ops/leak-alerts"),
  ]);
  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>{t("tests")}</CardTitle>
        </CardHeader>
        <CardContent>
          <ListFilters
            fa={fa}
            title={t("tests")}
            search={fa ? "عنوان، شناسه یا مهارت" : "Title, slug or skill"}
            total={tests.total}
            sorts={[
              { value: "-created", label: fa ? "جدیدترین" : "Newest first" },
              { value: "created", label: fa ? "قدیمی‌ترین" : "Oldest first" },
            ]}
            selects={[
              {
                name: "status",
                label: t("status"),
                options: ["active", "draft", "retired"].map((value) => ({
                  value,
                  label: status.has(value) ? status(value) : value,
                })),
              },
            ]}
          >
            <Table>
              <THead>
                <TR>
                  <TH>{t("tests")}</TH>
                  <TH>{t("status")}</TH>
                  <TH>{t("version")}</TH>
                  <TH>{t("cut")}</TH>
                </TR>
              </THead>
              <TBody>
                {tests.items.map((x) => (
                  <TR key={x.id}>
                    <TD mobileLabel={t("tests")}>
                      <span className="font-medium">{pick(locale, x as never, "title")}</span>
                      {x.status !== "retired" && (
                        <AppLink
                          prefetch={false}
                          href={`/studio/review/${encodeURIComponent(x.id)}?version=${x.current_version}`}
                          className="flex min-h-11 w-fit items-center gap-2 text-sm font-medium underline underline-offset-4"
                        >
                          <BookOpenCheck className="size-4" aria-hidden />
                          {fa ? "بازبینی پرسش‌ها" : "Review questions"}
                        </AppLink>
                      )}
                    </TD>
                    <TD mobileLabel={t("status")}>
                      <Status value={x.status} />
                    </TD>
                    <TD mobileLabel={t("version")}>{f.digits(x.current_version)}</TD>
                    <TD mobileLabel={t("cut")}>
                      {x.cut_score == null ? "—" : f.number(x.cut_score)}
                      <span className="block max-w-prose text-xs text-muted">{fa ? x.cut_note_fa : x.cut_note_en}</span>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            <Pager path="/studio" params={query} next={tests.next_cursor} />
          </ListFilters>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("calibration")}</CardTitle>
        </CardHeader>
        <CardContent>
          {!calibration?.length ? (
            <p className="text-sm text-muted">{t("noCalibration")}</p>
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>#</TH>
                  <TH>{fa ? "پیشنهاد" : "Proposal"}</TH>
                  <TH>{t("a")}</TH>
                  <TH>{t("b")}</TH>
                  <TH> </TH>
                </TR>
              </THead>
              <TBody>
                {calibration.map((p) => (
                  <TR key={p.item_id}>
                    <TD mobileLabel="#" dir="ltr">
                      {p.item_id}
                    </TD>
                    <TD mobileLabel={fa ? "پیشنهاد" : "Proposal"}>
                      {p.proposal === "activate" ? (fa ? "فعال‌سازی" : "Activate") : fa ? "بازنشستگی" : "Retire"}
                      <p className="text-xs text-muted">{p.reason}</p>
                    </TD>
                    <TD mobileLabel={t("a")}>{p.a?.toFixed(2)}</TD>
                    <TD mobileLabel={t("b")}>{p.b?.toFixed(2)}</TD>
                    <TD mobileLabel={null}>
                      <CalibrationButtons id={p.item_id} />
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("leaks")}</CardTitle>
        </CardHeader>
        <CardContent>
          {!leaks?.length ? (
            <p className="text-sm text-muted">{t("noLeaks")}</p>
          ) : (
            <ul className="text-sm">
              {leaks.map((l, i) => (
                <li key={l.id ?? i}>
                  {l.item_id} {l.note}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default async function StudioPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("ops.studio");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={3} label="…" />}>
        <Guard need="ops">
          <Studio search={searchParams} />
        </Guard>
      </Suspense>
    </>
  );
}
