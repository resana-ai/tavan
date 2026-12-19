import { getTranslations, setRequestLocale } from "next-intl/server";
import { Link } from "@/i18n/navigation";

export default async function LockedPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("locked");
  return (
    <main id="main" className="mx-auto flex max-w-lg flex-col gap-3 px-4 py-16">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <p className="text-muted">{t("body")}</p>
      <Link href="/resume" className="font-medium text-product-fg hover:underline">
        /resume
      </Link>
    </main>
  );
}
