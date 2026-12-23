import { ProductFigure } from "@/components/product-figure";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Guard } from "@/components/forbidden";
import { type Page, get } from "@/lib/call";
import { pick } from "@/lib/locale";
import type { RoleTemplate, TestSummary } from "@/lib/types";
import { BuilderForm } from "./builder-form";

type Props = { params: Promise<{ locale: string }> };

async function Builder() {
  const locale = await getLocale();
  const [templates, tests] = await Promise.all([
    get<Page<RoleTemplate>>("/v1/role-templates", { limit: 50 }),
    get<Page<TestSummary>>("/v1/tests", { limit: 100 }),
  ]);
  return (
    <BuilderForm
      templates={templates.items.map((x) => ({ id: x.id, title: pick(locale, x as never, "title") }))}
      tests={tests.items.map((x) => ({ id: x.id, title: pick(locale, x as never, "title"), minutes: x.duration_min }))}
    />
  );
}

export default async function NewAssessmentPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("assessments.builder");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/org/assessments", "/org/assessments/plan"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={2} label="…" />}>
        <Guard need="recruiter">
          <Builder />
        </Guard>
      </Suspense>
    </>
  );
}
