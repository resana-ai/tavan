import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Guard } from "@/components/forbidden";
import { SettingsNav } from "@/components/settings-nav";
import { get } from "@/lib/call";
import { env } from "@/lib/env";

type Props = { params: Promise<{ locale: string }> };
const SCOPES = ["tavan.assessments:read", "tavan.assessments:write", "tavan.invitations:write", "tavan.results:read"];

async function Keys() {
  const t = await getTranslations("org.apiKeys");
  const usage = await get<{ features: string[] }>("/v1/org/usage");
  const on = usage.features.includes("api");
  const api = env().PUBLIC_API_URL;
  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardContent className="flex flex-col gap-3 pt-5">
          <p className="font-medium">{t("plan", { state: on ? t("on") : t("off") })}</p>
          <p className="text-sm text-fg">{t("description")}</p>
          <p className="text-sm font-semibold">{t("scopes")}</p>
          <ul className="list-inside list-disc text-sm [overflow-wrap:anywhere]" dir="ltr">
            {SCOPES.map((s) => (
              <li key={s}>
                <code>{s}</code>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("howTitle")}</CardTitle>
        </CardHeader>
        <CardContent>
          <p id="api-by-reference" className="mb-2 text-sm text-fg">
            {t("byRef")}
          </p>
          <pre
            role="region"
            aria-labelledby="api-by-reference"
            dir="ltr"
            className="rounded-md bg-surface-2 p-3 text-xs leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere]"
          >
            <code>{`curl -H "Authorization: Bearer $TAVAN_API_KEY" \\\n  -H "X-Resana-Org: $ORG_ID" \\\n  "${api}/v1/attempts/by-ref?external_ref=kadr:app_01J9X2Y3Z4"`}</code>
          </pre>
        </CardContent>
      </Card>
    </div>
  );
}

export default async function ApiKeysPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("org.apiKeys");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={2} label="…" />}>
        <Guard need="admin">
          <SettingsNav current="api-keys" />
          <Keys />
        </Guard>
      </Suspense>
    </>
  );
}
