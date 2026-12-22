import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { Guard } from "@/components/forbidden";
import { get } from "@/lib/call";
import type { Assessment } from "@/lib/types";
import { InviteForms } from "./invite-form";

type Props = { params: Promise<{ locale: string; id: string }> };

async function InviteAccess({ id, locale }: { id: string; locale: string }) {
  const assessment = await get<Assessment>(`/v1/assessments/${id}`);
  if (assessment.status === "active" && !assessment.code_off) return <InviteForms id={id} />;
  const t = await getTranslations("assessments.detail");
  const fa = locale === "fa";
  const reason =
    assessment.status === "archived"
      ? fa
        ? "برای دعوت افراد، نسخه‌ای تازه از این آزمون بایگانی‌شده بسازید."
        : "Create a new version of this archived assessment before inviting people."
      : assessment.code_off
        ? t(assessment.status === "active" ? "codeOffActive" : "codeOffDraft")
        : fa
          ? "ابتدا نسخهٔ سؤال‌ها را بررسی و آزمون را منتشر کنید."
          : "Review the question versions and publish this assessment before inviting people.";
  return (
    <div className="space-y-4">
      <Alert tone="info" title={assessment.title}>
        {reason}
      </Alert>
      <Button asChild variant="outline">
        <AppLink href={`/org/assessments/${id}`}>{fa ? "بازگشت به آزمون" : "Back to assessment"}</AppLink>
      </Button>
    </div>
  );
}

export default async function InvitePage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("assessments.invite");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={null}>
        <Guard need="recruiter">
          <InviteAccess id={id} locale={locale} />
        </Guard>
      </Suspense>
    </>
  );
}
