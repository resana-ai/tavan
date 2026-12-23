import { ProductFigure } from "@/components/product-figure";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Guard } from "@/components/forbidden";
import { ReviewQueue } from "@/components/review-queue";

type Props = {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

export default async function ReviewPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("review");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/org/assessments", "/org/items"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={2} label="…" />}>
        <Guard need="reviewer">
          <ReviewQueue path="/org/review" kinds={["essay_grade", "integrity", "appeal"]} search={searchParams} />
        </Guard>
      </Suspense>
    </>
  );
}
