import { Alert } from "@resana/ui/alert";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Link, redirect } from "@/i18n/navigation";
import { env } from "@/lib/env";
import { api } from "@/lib/server";
import type { AttemptView } from "@/lib/types";
import { DoneScreen } from "./done-screen";

export default async function DonePage({ params }: { params: Promise<{ locale: string; attemptId: string }> }) {
  const { locale, attemptId } = await params;
  setRequestLocale(locale);
  const { data } = await api<AttemptView>("GET", `/v1/attempts/${attemptId}`, { attempt: attemptId });
  if (data?.status === "in_progress") {
    return redirect({ href: `/a/${attemptId}/check`, locale });
  }
  if (!data || !["submitted", "scored", "scored_provisional"].includes(data.status)) {
    const t = await getTranslations();
    return (
      <main id="main" className="mx-auto flex max-w-xl flex-col gap-4 px-4 py-12">
        <Alert tone="warning">{t("done.unconfirmed")}</Alert>
        <Link className="font-medium underline" href={`/a/${attemptId}/check`}>
          {t("common.retry")}
        </Link>
      </main>
    );
  }
  return <DoneScreen attemptId={attemptId} mode={data.mode} submittedAt={data.submitted_at} webUrl={env().WEB_URL} />;
}
