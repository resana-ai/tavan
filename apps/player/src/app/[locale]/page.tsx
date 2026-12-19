import { cookies } from "next/headers";
import { ATTEMPT_COOKIE_PREFIX, USER_COOKIE } from "@/lib/constants";
import { PlayerSignOut } from "@/components/player-sign-out";
import { Alert } from "@resana/ui/alert";
import { ProductIcon } from "@resana/ui/product-icon";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Link } from "@/i18n/navigation";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ auth?: string }> };

export default async function Home({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("home");
  const { auth } = await searchParams;
  const jar = await cookies();
  const active = jar.has(USER_COOKIE) || jar.getAll().some(({ name }) => name.startsWith(ATTEMPT_COOKIE_PREFIX));
  return (
    <main
      id="main"
      className="mx-auto flex min-h-dvh max-w-xl flex-col items-center justify-center gap-5 px-4 text-center"
    >
      <ProductIcon product="tavan" size={56} />
      <h1 className="text-3xl font-bold">{t("title")}</h1>
      {auth === "failed" ? (
        <Alert tone="danger" title={t("failed")}>
          <a
            className="flex min-h-11 w-fit items-center font-semibold underline underline-offset-4"
            href={locale === "fa" ? "/api/auth/login?retry=fa" : "/api/auth/login?retry=en"}
            referrerPolicy="no-referrer"
          >
            {locale === "fa" ? "تلاش دوباره برای ورود" : "Retry sign-in"}
          </a>
        </Alert>
      ) : null}
      <p className="text-muted">{t("body")}</p>
      <Link href="/resume" className="font-medium text-product-fg hover:underline">
        {t("resume")}
      </Link>
      {active ? <PlayerSignOut fa={locale === "fa"} /> : null}
    </main>
  );
}
