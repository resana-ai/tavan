import { FeatureMenu } from "@/components/feature-menu";
import { Button } from "@resana/ui/button";
import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ThemeToggle } from "@resana/ui/theme";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";
import { AppLink } from "@/components/app-link";
import { Brand } from "@/components/brand";
import { SignInHere } from "@/components/sign-in-here";
import { hasSession } from "@/lib/session";

/** Header and footer of the pages anyone can open: catalogue, test pages and the badge verification page. */
export async function PublicShell({ children, path = "/" }: { children: ReactNode; path?: string }) {
  const t = await getTranslations("publicNav");
  const signedIn = await hasSession();
  const here = (await getLocale()) === "en" ? `/en${path === "/" ? "" : path}` : path;
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-surface focus:p-3">
        {t("skip")}
      </a>
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center gap-2 px-3 sm:gap-4 sm:px-4">
          <AppLink href="/" className="flex items-center gap-3">
            <Brand />
          </AppLink>
          <FeatureMenu />
          <div className="ms-auto flex items-center gap-2">
            <LocaleSwitcher
              options={[
                { locale: "fa", href: path },
                { locale: "en", href: `/en${path === "/" ? "" : path}` },
              ]}
            />
            <ThemeToggle />
            <Button asChild size="sm">
              {signedIn ? (
                <AppLink href="/dashboard">{t("dashboard")}</AppLink>
              ) : (
                <SignInHere returnTo={here}>{t("signIn")}</SignInHere>
              )}
            </Button>
          </div>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        {children}
      </main>
      <footer className="border-t border-line py-6 text-center text-xs text-muted">{t("footer")}</footer>
    </div>
  );
}
