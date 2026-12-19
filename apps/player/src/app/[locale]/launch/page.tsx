import { setRequestLocale } from "next-intl/server";
import { Launcher } from "./launcher";

export default async function LaunchPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <Launcher />;
}
