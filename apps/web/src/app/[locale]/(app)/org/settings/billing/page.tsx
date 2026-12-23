import { Card, CardContent } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { Progress } from "@resana/ui/progress";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Guard } from "@/components/forbidden";
import { SettingsNav } from "@/components/settings-nav";
import { get } from "@/lib/call";
import { formatter } from "@/lib/format";

type Props = { params: Promise<{ locale: string }> };
interface Usage {
  plan: string;
  quotas: Record<string, { used: number; limit: number | null; share: number }>;
  features: string[];
}

async function Billing() {
  const t = await getTranslations("org.billing");
  const f = formatter(await getLocale());
  const u = await get<Usage>("/v1/org/usage");
  return (
    <Card>
      <CardContent className="flex flex-col gap-4 pt-5">
        <p>
          <span className="text-muted">{t("plan")}: </span>
          <strong>{u.plan}</strong>
        </p>
        <ul className="flex flex-col gap-3">
          {Object.entries(u.quotas).map(([key, q]) => (
            <li key={key}>
              <Progress
                value={Math.min(100, Math.round(q.share * 100))}
                label={t.has(`quota.${key}`) ? t(`quota.${key}`) : key}
                valueText={
                  q.limit == null ? t("unlimited") : t("used", { used: f.number(q.used), limit: f.number(q.limit) })
                }
              />
            </li>
          ))}
        </ul>
        <p className="text-sm text-muted">
          {t("features")}: {u.features.join("، ") || "—"}
        </p>
      </CardContent>
    </Card>
  );
}

export default async function BillingPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("org.billing");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={1} label="…" />}>
        <Guard need="admin">
          <SettingsNav current="billing" />
          <Billing />
        </Guard>
      </Suspense>
    </>
  );
}
