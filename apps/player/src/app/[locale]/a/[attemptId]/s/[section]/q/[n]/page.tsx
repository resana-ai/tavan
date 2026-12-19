import { Alert } from "@resana/ui/alert";
import { setRequestLocale } from "next-intl/server";
import { QuestionScreen } from "@/components/question-screen";
import { api } from "@/lib/server";
import type { SectionBundle } from "@/lib/types";

type Props = { params: Promise<{ locale: string; attemptId: string; section: string; n: string }> };

export default async function QuestionPage({ params }: Props) {
  const { locale, attemptId, section, n } = await params;
  setRequestLocale(locale);
  const index = Number(section);
  const result = await api<SectionBundle>("GET", `/v1/attempts/${attemptId}/sections/${index}`, { attempt: attemptId });
  if (!result.ok || !result.data)
    return (
      <main id="main" className="mx-auto max-w-lg px-4 py-10">
        <Alert tone="warning">{result.problem?.title ?? "—"}</Alert>
      </main>
    );
  return <QuestionScreen bundle={result.data} section={index} n={Math.max(0, Number(n) || 0)} attemptId={attemptId} />;
}
