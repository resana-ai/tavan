import { Alert } from "@resana/ui/alert";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { AttemptProvider } from "@/components/attempt-provider";
import { ExamChrome, ExamPages } from "@/components/exam-chrome";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/server";
import type { AttemptView } from "@/lib/types";

/** Every page of an attempt shares one provider: the answer queue, the clock and the connection state. */
export default async function AttemptLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string; attemptId: string }>;
}) {
  const { locale, attemptId } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("locked");
  const result = await api<AttemptView>("GET", `/v1/attempts/${attemptId}`, { attempt: attemptId });
  if (!result.ok || !result.data) {
    const locked = result.problem?.code === "device_session_locked";
    return (
      <main id="main" className="mx-auto flex max-w-lg flex-col gap-4 px-4 py-16">
        <Alert tone={locked ? "warning" : "danger"} title={locked ? t("title") : result.problem?.title}>
          {locked ? t("body") : null}
        </Alert>
        <Link href="/resume" className="font-medium text-product-fg hover:underline">
          {(await getTranslations("home"))("resume")}
        </Link>
      </main>
    );
  }
  return (
    <AttemptProvider initial={result.data}>
      <ExamChrome title={result.data.title} />
      <ExamPages>{children}</ExamPages>
    </AttemptProvider>
  );
}
