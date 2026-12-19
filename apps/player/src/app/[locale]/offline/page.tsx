import { setRequestLocale } from "next-intl/server";
import { Recovery } from "./recovery";

// Public, locale-only shell. It never reads cookies, an attempt or any server data.
export default async function OfflinePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <Recovery />;
}
