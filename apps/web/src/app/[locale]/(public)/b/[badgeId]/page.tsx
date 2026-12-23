import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { SectionTitle } from "@resana/ui/section-title";
import { BadgeCheck, BadgeX } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { PublicShell } from "@/components/public-shell";
import { optional } from "@/lib/api/server";
import { call } from "@/lib/call";
import { env } from "@/lib/env";
import { formatter } from "@/lib/format";

type Props = { params: Promise<{ locale: string; badgeId: string }> };

interface BadgePage {
  id: string;
  status: "active" | "expired" | "revoked" | "unknown";
  valid: boolean;
  checks: Record<string, string>;
  holder: string | null;
  achievement: { name_fa: string; name_en: string; criteria_md: string };
  level: string;
  level_fa: string;
  level_en: string;
  test_version: number;
  issuer: { id: string; name: string; url: string };
  issued_at: string;
  expires_at: string;
  revoked_at: string | null;
  credential_url: string;
  verify_url: string;
  cut_note_fa: string;
  cut_note_en: string;
  not_official_fa: string;
  not_official_en: string;
  checked_at: string;
}

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "badge" });
  return { title: t("title"), robots: { index: false } };
}

export default async function BadgeVerifyPage({ params }: Props) {
  const { locale, badgeId } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("badge");
  const f = formatter(locale);
  const lang = locale === "en" ? "en" : "fa";
  // only a 404 means "no such badge"; an outage goes to the error page, never to "not valid"
  const page = optional(
    await call<BadgePage>("GET", `/v1/badges/${encodeURIComponent(badgeId)}/page`, { anonymous: true }),
  );
  if (!page) {
    return (
      <PublicShell path={`/b/${badgeId}`}>
        <Alert tone="danger" title={t("unknown")}>
          {t("invalid")}
        </Alert>
      </PublicShell>
    );
  }
  const tone = page.status === "active" ? "success" : page.status === "expired" ? "warning" : "danger";
  const label = page.status === "active" ? t("valid") : page.status === "expired" ? t("expired") : t("revoked");
  const body =
    page.status === "active" ? t("validBody") : page.status === "expired" ? t("expiredBody") : t("revokedBody");
  const name = lang === "en" ? page.achievement.name_en : page.achievement.name_fa;
  const levelText = lang === "en" ? page.level_en : page.level_fa;
  return (
    <PublicShell path={`/b/${badgeId}`}>
      <article aria-labelledby="badge-title" className="mx-auto flex max-w-2xl flex-col gap-4">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              {page.valid ? (
                <BadgeCheck aria-hidden className="size-10 text-success-fg" />
              ) : (
                <BadgeX aria-hidden className="size-10 text-danger-fg" />
              )}
              <div>
                <p className="text-sm text-muted">{t("title")}</p>
                <CardTitle id="badge-title" className="text-2xl">
                  {name}
                </CardTitle>
              </div>
              <Badge tone={tone} className="ms-auto" dot>
                {label}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Alert tone={tone}>{body}</Alert>
            <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2 text-sm">
              {page.holder ? (
                <>
                  <dt className="text-muted">{t("holder")}</dt>
                  <dd>{page.holder}</dd>
                </>
              ) : null}
              <dt className="text-muted">{t("level")}</dt>
              <dd>{levelText}</dd>
              <dt className="text-muted">{t("version")}</dt>
              <dd>{f.digits(page.test_version)}</dd>
              <dt className="text-muted">{t("issuer")}</dt>
              <dd>{page.issuer.name}</dd>
              <dt className="text-muted">{t("issued")}</dt>
              <dd>{f.date(page.issued_at)}</dd>
              <dt className="text-muted">{t("expires")}</dt>
              <dd>{f.date(page.expires_at)}</dd>
            </dl>
            {page.achievement.criteria_md ? (
              <section aria-labelledby="criteria">
                <SectionTitle id="criteria" className="mb-1 text-sm font-semibold">
                  {t("criteria")}
                </SectionTitle>
                <p className="text-sm text-muted">{page.achievement.criteria_md}</p>
              </section>
            ) : null}
            <section aria-labelledby="checks">
              <SectionTitle id="checks" className="mb-1 text-sm font-semibold">
                {t("checks")}
              </SectionTitle>
              <ul className="text-sm">
                {Object.entries(page.checks).map(([key, value]) => (
                  <li key={key} className="flex justify-between border-b border-line py-1">
                    <span>{t.has(`check.${key}`) ? t(`check.${key}`) : key}</span>
                    <span className="font-medium">
                      {t.has(`checkValue.${value}`) ? t(`checkValue.${value}`) : value}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-muted">{t("checkedAt", { time: f.dateTime(page.checked_at) })}</p>
            </section>
            <p className="text-xs text-muted">{t("noScore")}</p>
            <p className="text-xs text-muted">{lang === "en" ? page.cut_note_en : page.cut_note_fa}</p>
            <p className="text-xs text-muted">{lang === "en" ? page.not_official_en : page.not_official_fa}</p>
            <a
              className="text-sm text-product-fg hover:underline"
              href={`${env().PUBLIC_API_URL}/v1/badges/${page.id}`}
              rel="nofollow"
            >
              {t("credential")}
            </a>
          </CardContent>
        </Card>
      </article>
    </PublicShell>
  );
}
