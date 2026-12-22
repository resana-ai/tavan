import { ProductFigure } from "@/components/product-figure";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { BarList, ColumnChart } from "@resana/ui/chart";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { BRAND_ID } from "@/lib/constants";
import { get } from "@/lib/call";
import { formatter } from "@/lib/format";
import type { Progress } from "@/lib/types";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "progress" });
  return { title: t("title") };
}

async function ProgressView() {
  const t = await getTranslations("progress");
  const f = formatter(await getLocale());
  const data = await get<Progress>("/v1/me/progress");
  if (data.points.length === 0) {
    return (
      <Card>
        <EmptyState art="chart" product={BRAND_ID} locale={f.locale} title={t("empty")} description={t("emptyBody")} />
      </Card>
    );
  }
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle>{t("chart")}</CardTitle>
        </CardHeader>
        <CardContent>
          <ColumnChart
            caption={t("chart")}
            data={data.points.slice(-12).map((p) => ({
              label: f.digits(p.jalali.slice(5)),
              value: p.scaled,
              display: f.number(Math.round(p.scaled)),
            }))}
          />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("weak")}</CardTitle>
        </CardHeader>
        <CardContent>
          <BarList
            caption={t("weak")}
            max={100}
            data={data.weak_areas.map((w) => ({
              label: w.section,
              value: w.average,
              display: f.number(Math.round(w.average)),
            }))}
          />
        </CardContent>
      </Card>
      {data.next ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("next")}</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="font-medium">{data.next.section}</p>
            <p className="text-sm text-muted">{data.next.hint}</p>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

export default async function ProgressPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("progress");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/tests", "/me/attempts"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={2} label="…" />}>
        <ProgressView />
      </Suspense>
    </>
  );
}
