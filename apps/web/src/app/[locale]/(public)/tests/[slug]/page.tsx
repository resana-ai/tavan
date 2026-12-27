import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Calculator, Code2 } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { PublicShell } from "@/components/public-shell";
import { get, getOptional } from "@/lib/call";
import { env } from "@/lib/env";
import { formatter } from "@/lib/format";
import { pick } from "@/lib/locale";
import { hasSession } from "@/lib/session";
import type { Entitlements, SampleQuestion, TestDetail } from "@/lib/types";
import { StartPanel } from "./start-panel";

type Props = { params: Promise<{ locale: string; slug: string }> };

export async function generateMetadata({ params }: Props) {
  const { slug, locale } = await params;
  const test = await get<TestDetail>(`/v1/tests/${slug}`, undefined, { anonymous: true }).catch(() => null);
  return test
    ? { title: pick(locale, test as never, "title"), description: pick(locale, test as never, "summary") }
    : {};
}

async function Detail({ slug }: { slug: string }) {
  const locale = await getLocale();
  const t = await getTranslations("test");
  const s = await getTranslations("status");
  const f = formatter(locale);
  const test = await get<TestDetail>(`/v1/tests/${slug}`, undefined, { anonymous: true });
  const samples = await get<SampleQuestion[]>(`/v1/tests/${slug}/sample`, undefined, { anonymous: true }).catch(
    () => [],
  );
  const signedIn = await hasSession();
  const ent = signedIn ? await getOptional<Entitlements>("/v1/me/entitlements") : null;
  const hasCredit = Boolean(ent?.exam_credits.some((c) => c.test_id === test.id));
  const meaning = test.level_meaning;
  const levelText = meaning[locale === "en" ? `${test.level}_en` : test.level];
  return (
    <>
      <PageHeader
        title={pick(locale, test as never, "title")}
        description={pick(locale, test as never, "summary")}
        meta={
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="product">{s(test.level)}</Badge>
            <Badge tone="neutral">
              {t("questionsAndMinutes", {
                questions: f.digits(test.question_count),
                minutes: f.digits(test.duration_min),
              })}
            </Badge>
            <Badge tone="outline">{t("validity", { months: f.digits(test.validity_months) })}</Badge>
          </div>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader>
              <CardTitle>{t("sections")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="divide-y divide-line">
                {test.sections.map((section) => (
                  <li key={section.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <span className="font-medium">{pick(locale, section as never, "title")}</span>
                    <span className="flex items-center gap-2 text-sm text-muted">
                      {section.coding ? (
                        <Badge tone="info">
                          <Code2 aria-hidden />
                          {t("coding")}
                        </Badge>
                      ) : null}
                      {section.calculator ? (
                        <Badge tone="neutral">
                          <Calculator aria-hidden />
                          {t("calculator")}
                        </Badge>
                      ) : null}
                      {t("sectionMeta", { questions: f.digits(section.question_count) })}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-sm text-muted">{levelText}</p>
            </CardContent>
          </Card>
          {samples.length ? (
            <Card>
              <CardHeader>
                <CardTitle>{t("sample")}</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                {samples.slice(0, 2).map((q, i) => (
                  <div key={i}>
                    <p className="font-medium">{q.body_md.replaceAll("`", "")}</p>
                    <ul className="mt-2 list-inside list-disc text-sm text-muted">
                      {q.options.map((o) => (
                        <li key={o.id}>{o.text_md.replaceAll("`", "")}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}
          <Card>
            <CardHeader>
              <CardTitle>{t("signals")}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="mb-2 text-sm text-muted">{t("signalsBody")}</p>
              <ul className="list-inside list-disc text-sm">
                {test.signals.map((sig) => (
                  <li key={sig}>{t.has(`signal.${sig}`) ? t(`signal.${sig}`) : sig}</li>
                ))}
              </ul>
              <p className="mt-3 text-sm">
                <span className="font-semibold">{t("aiPolicy")}: </span>
                {t.has(`ai.${test.ai_policy}`) ? t(`ai.${test.ai_policy}`) : test.ai_policy}
              </p>
              <p className="mt-3 text-xs text-muted">{pick(locale, test as never, "cut_note")}</p>
              <p className="mt-1 text-xs text-muted">{locale === "en" ? test.not_official_en : test.not_official}</p>
            </CardContent>
          </Card>
        </div>
        <aside aria-label={t("start")}>
          <StartPanel
            slug={test.slug}
            testId={test.id}
            priceDisplay={test.price_display}
            hasCredit={hasCredit}
            signedIn={signedIn}
            devTools={env().DEV_TOOLS}
            practiceRemaining={ent ? ent.practice.remaining : null}
            codeOff={test.code_off === true}
            returnTo={`${locale === "en" ? "/en" : ""}/tests/${test.slug}`}
          />
        </aside>
      </div>
    </>
  );
}

export default async function TestPage({ params }: Props) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  return (
    <PublicShell path={`/tests/${slug}`}>
      <Suspense fallback={<SkeletonCards count={3} label="…" />}>
        <Detail slug={slug} />
      </Suspense>
    </PublicShell>
  );
}
