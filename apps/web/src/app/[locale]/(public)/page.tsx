import GuideArt from "@/components/guide-art";
import { ProductGuide } from "@/components/product-guide";
import { SignInNotice } from "@/components/sign-in-notice";
import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { SectionTitle } from "@resana/ui/section-title";
import { SkeletonCards } from "@resana/ui/skeleton";
import { ArrowLeft, Fingerprint, ShieldCheck, WifiOff } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { PublicShell } from "@/components/public-shell";
import { type Page, get } from "@/lib/call";
import { formatter } from "@/lib/format";
import { pick } from "@/lib/locale";
import type { TestSummary } from "@/lib/types";

async function Featured() {
  const locale = await getLocale();
  const t = await getTranslations("catalog");
  const f = formatter(locale);
  const page = await get<Page<TestSummary>>("/v1/tests", { limit: 6 }, { anonymous: true }).catch(() => null);
  if (!page) return null;
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {page.items.map((test) => (
        <AppLink key={test.id} href={`/tests/${test.slug}`} className="block">
          <Card interactive className="h-full">
            <CardHeader>
              <CardTitle>{pick(locale, test as never, "title")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <p className="line-clamp-2 text-sm text-muted">{pick(locale, test as never, "summary")}</p>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <Badge tone="product">
                  {f.digits(test.duration_min)} {t("duration")}
                </Badge>
                {test.has_coding ? <Badge tone="info">{t("coding")}</Badge> : null}
                {test.is_new ? <Badge tone="success">{t("isNew")}</Badge> : null}
              </div>
            </CardContent>
          </Card>
        </AppLink>
      ))}
    </div>
  );
}

export default async function Home({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("home");
  const pillars = [
    { icon: <WifiOff aria-hidden />, title: t("pillars.fair"), body: t("pillars.fairBody") },
    { icon: <Fingerprint aria-hidden />, title: t("pillars.private"), body: t("pillars.privateBody") },
    { icon: <ShieldCheck aria-hidden />, title: t("pillars.verifiable"), body: t("pillars.verifiableBody") },
  ];
  return (
    <PublicShell path="/">
      <SignInNotice fa={locale === "fa"} />
      <section className="product-hero">
        <div className="product-copy">
          <h1 className="tracking-display max-w-3xl text-balance text-4xl font-bold sm:text-5xl">{t("title")}</h1>
          <p className="max-w-prose text-pretty text-lg text-muted">{t("subtitle")}</p>
          <div className="flex flex-wrap gap-3">
            <Button asChild size="lg">
              {/* a full page load: the route handler redirects to "Sign in with Resana" */}
              <a href={`/api/auth/login?returnTo=${locale === "en" ? "/en" : ""}/dashboard`}>
                {t("start")}
                <ArrowLeft aria-hidden className="ltr:rotate-180" />
              </a>
            </Button>
            <Button asChild size="lg" variant="outline">
              <AppLink href="/tests">{t("browse")}</AppLink>
            </Button>
          </div>
        </div>
        <ProductFigure />
      </section>
      <ProductGuide fa={locale === "fa"} />
      <section aria-labelledby="why" className="py-8">
        <SectionTitle id="why" className="mb-4 text-xl font-bold">
          {t("pillars.title")}
        </SectionTitle>
        <div className="grid gap-4 md:grid-cols-3">
          {pillars.map((p) => (
            <Card key={p.title}>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  {p.icon}
                  {p.title}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-muted">{p.body}</CardContent>
            </Card>
          ))}
        </div>
      </section>
      <section aria-labelledby="featured" className="py-8">
        <SectionTitle id="featured" className="mb-4 text-xl font-bold">
          {t("featured")}
        </SectionTitle>
        <Suspense fallback={<SkeletonCards count={3} label="…" />}>
          <Featured />
        </Suspense>
      </section>
      <section aria-labelledby="how" className="py-8">
        <SectionTitle id="how" className="mb-4 text-xl font-bold">
          {t("howTitle")}
        </SectionTitle>
        <ol className="grid gap-4 md:grid-cols-3">
          {(["one", "two", "three"] as const).map((k, i) => (
            <li key={k} className="rounded-card border border-line bg-surface p-5">
              <p className="mb-2 text-sm font-semibold text-product-fg">{formatter(locale).digits(i + 1)}</p>
              <p className="font-bold">{t(`how.${k}`)}</p>
              <p className="text-sm text-muted">{t(`how.${k}Body`)}</p>
            </li>
          ))}
        </ol>
      </section>
      <GuideArt locale={locale === "fa" ? "fa" : "en"} />
    </PublicShell>
  );
}
