import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { Status } from "@/components/status";
import { get } from "@/lib/call";
import { formatter } from "@/lib/format";
import { pick } from "@/lib/locale";
import type { AttemptRow, Entitlements, TestDetail } from "@/lib/types";
import { StartPanel } from "../../../(public)/tests/[slug]/start-panel";
import { env } from "@/lib/env";

type Props = { params: Promise<{ locale: string; slug: string }> };

async function Practice({ slug }: { slug: string }) {
  const locale = await getLocale();
  const t = await getTranslations("practice");
  const f = formatter(locale);
  const test = await get<TestDetail>(`/v1/tests/${slug}`);
  const [attempts, ent] = await Promise.all([
    get<AttemptRow[]>("/v1/me/attempts", { mode: "practice" }),
    get<Entitlements>("/v1/me/entitlements"),
  ]);
  const mine = attempts.filter((row) => row.test_id === test.id);
  return (
    <>
      <PageHeader
        title={t("title", { name: pick(locale, test as never, "title") })}
        description={`${t("description")} ${t("remaining", { n: ent.plus ? "∞" : f.number(ent.practice.remaining) })}`}
        actions={
          <AppLink href={`/tests/${slug}`} className="text-sm font-medium hover:underline">
            {t("toTest")}
          </AppLink>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardHeader>
            <CardTitle>{t("history")}</CardTitle>
          </CardHeader>
          <CardContent>
            {mine.length === 0 ? (
              <p className="text-sm text-muted">{t("none")}</p>
            ) : (
              <Table>
                <THead>
                  <TR>
                    <TH>{t("history")}</TH>
                    <TH>%</TH>
                    <TH> </TH>
                  </TR>
                </THead>
                <TBody>
                  {mine.map((row) => (
                    <TR key={row.id}>
                      <TD mobileLabel={t("history")}>{f.dateTime(row.started_at)}</TD>
                      <TD mobileLabel="%">
                        {row.scaled == null ? <Status value={row.status} /> : f.number(Math.round(row.scaled))}
                      </TD>
                      <TD mobileLabel={null}>
                        <AppLink href={`/me/attempts/${row.id}`} className="text-product-fg hover:underline">
                          {t("toTest")}
                        </AppLink>
                      </TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            )}
          </CardContent>
        </Card>
        <StartPanel
          slug={test.slug}
          testId={test.id}
          priceDisplay={test.price_display}
          hasCredit={ent.exam_credits.some((c) => c.test_id === test.id)}
          signedIn
          devTools={env().DEV_TOOLS}
          practiceRemaining={ent.plus ? null : ent.practice.remaining}
          returnTo={`/practice/${slug}`}
        />
      </div>
    </>
  );
}

export default async function PracticePage({ params }: Props) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  return (
    <Suspense fallback={<SkeletonCards count={2} label="…" />}>
      <Practice slug={slug} />
    </Suspense>
  );
}
