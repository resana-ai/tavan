import { ProductFigure } from "@/components/product-figure";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { BRAND_ID } from "@/lib/constants";
import { type Page, get } from "@/lib/call";
import { formatter } from "@/lib/format";
import type { BadgeRow } from "@/lib/types";
import { BadgeCard } from "./badge-card";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "badges" });
  return { title: t("title") };
}

async function Wallet() {
  const t = await getTranslations("badges");
  const s = await getTranslations("status");
  const f = formatter(await getLocale());
  const page = await get<Page<BadgeRow>>("/v1/me/badges", { limit: 50 });
  if (page.items.length === 0) {
    return (
      <Card>
        <EmptyState art="shield" product={BRAND_ID} locale={f.locale} title={t("empty")} description={t("emptyBody")} />
      </Card>
    );
  }
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {page.items.map((b) => (
        <BadgeCard
          key={b.id}
          badge={{
            id: b.id,
            name_fa: b.name_fa,
            name_en: b.name_en,
            level: s(b.level),
            status: b.status,
            visibility: b.visibility,
            verify_url: b.verify_url,
            issued: f.date(b.issued_at),
            expires: f.date(b.expires_at),
          }}
        />
      ))}
    </div>
  );
}

export default async function BadgesPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("badges");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/tests", "/me/attempts"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={2} label="…" />}>
        <Wallet />
      </Suspense>
    </>
  );
}
