import { ProductFigure } from "@/components/product-figure";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Guard } from "@/components/forbidden";
import { type Page, get } from "@/lib/call";
import { getMe } from "@/lib/session";
import type { RoleTemplate, TestSummary, Assessment } from "@/lib/types";
import { referenceRows } from "./plan";
import { Planner } from "./planner";

async function Catalogue() {
  const fa = (await getLocale()) !== "en";
  const [me, roles, history, catalogue] = await Promise.all([
    getMe(),
    get<Page<RoleTemplate>>("/v1/role-templates", { limit: 100 }),
    get<Page<Assessment>>("/v1/assessments", { limit: 100 }),
    get<Page<TestSummary>>("/v1/tests", { limit: 100 }),
  ]);
  if (!me?.org_id) return <p>{fa ? "یک سازمان را انتخاب کنید." : "Select a workspace to plan an assessment."}</p>;
  const tests = catalogue.items.map(
    ({ id, slug, skill_id, title_fa, title_en, duration_min, question_count, level, has_coding, version }) => ({
      id,
      slug,
      skill_id,
      title_fa,
      title_en,
      duration_min,
      question_count,
      level,
      has_coding,
      version,
    }),
  );
  return (
    <Planner
      key={me.org_id}
      org={me.org_id}
      fa={fa}
      tests={tests}
      references={referenceRows(tests, roles.items, history.items, fa)}
      limited={Boolean(roles.next_cursor || history.next_cursor || catalogue.next_cursor)}
    />
  );
}

export default async function PlanningPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader
          title={locale === "en" ? "Assessment planner" : "برنامه‌ریز ارزیابی"}
          description={
            locale === "en"
              ? "Compare role requirements with a shorter draft. Saving never sends invitations."
              : "نیازهای نقش را با طرحی کوتاه‌تر مقایسه کنید. ذخیرهٔ پیش‌نویس دعوت‌نامه نمی‌فرستد."
          }
        />
        <ProductFigure panel links={["/org/assessments", "/org/items"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={2} label="…" />}>
        <Guard need="recruiter">
          <Catalogue />
        </Guard>
      </Suspense>
    </>
  );
}
