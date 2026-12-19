import { setRequestLocale } from "next-intl/server";
import { RulesScreen } from "./rules-screen";

export default async function RulesPage({ params }: { params: Promise<{ locale: string; attemptId: string }> }) {
  const { locale, attemptId } = await params;
  setRequestLocale(locale);
  return <RulesScreen attemptId={attemptId} />;
}
