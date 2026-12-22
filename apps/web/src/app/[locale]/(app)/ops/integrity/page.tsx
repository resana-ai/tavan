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

export default async function OpsIntegrityPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("ops.integrity");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={2} label="…" />}>
        <Guard need="ops">
          <ReviewQueue path="/ops/integrity" kinds={["integrity", "appeal", "essay_grade"]} search={searchParams} />
        </Guard>
      </Suspense>
    </>
  );
}
