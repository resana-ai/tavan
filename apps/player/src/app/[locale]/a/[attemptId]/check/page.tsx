import { setRequestLocale } from "next-intl/server";
import { CheckScreen } from "./check-screen";

export default async function CheckPage({ params }: { params: Promise<{ locale: string; attemptId: string }> }) {
  const { locale, attemptId } = await params;
  setRequestLocale(locale);
  return <CheckScreen attemptId={attemptId} />;
}
