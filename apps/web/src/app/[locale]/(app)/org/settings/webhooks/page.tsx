import { Card, CardContent } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Guard } from "@/components/forbidden";
import { SettingsNav } from "@/components/settings-nav";
import { Status } from "@/components/status";
import { get } from "@/lib/call";
import { formatter } from "@/lib/format";
import { WebhookForm, WebhookRow } from "./forms";

type Props = { params: Promise<{ locale: string }> };
interface Hook {
  id: string;
  url_host?: string | null;
  events: string[];
  status: string;
  created_at?: string;
}

async function Hooks() {
  const t = await getTranslations("org.webhooks");
  const f = formatter(await getLocale());
  const [hooks, usage] = await Promise.all([
    get<Hook[] | { items: Hook[] }>("/v1/webhooks"),
    get<{ features: string[] }>("/v1/org/usage"),
  ]);
  const rows = Array.isArray(hooks) ? hooks : hooks.items;
  return (
    <div className="flex flex-col gap-6">
      {usage.features.includes("webhooks") ? (
        <Card>
          <CardContent className="pt-5">
            <WebhookForm />
          </CardContent>
        </Card>
      ) : (
        <p className="text-sm text-muted">{t("notIncluded")}</p>
      )}
      <Card>
        <CardContent className="pt-5">
          {rows.length === 0 ? (
            <p className="text-sm text-muted">{t("none")}</p>
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>{t("url")}</TH>
                  <TH>{t("events")}</TH>
                  <TH> </TH>
                </TR>
              </THead>
              <TBody>
                {rows.map((h) => (
                  <TR key={h.id}>
                    <TD mobileLabel={t("url")}>
                      <span dir="ltr">{h.url_host ?? h.id}</span> <Status value={h.status} />
                    </TD>
                    <TD mobileLabel={t("events")}>
                      {h.events
                        .map((e) =>
                          t.has(`event.${e.replaceAll(".", "_")}`) ? t(`event.${e.replaceAll(".", "_")}` as never) : e,
                        )
                        .join(f.locale === "fa" ? "، " : ", ")}
                    </TD>
                    <TD mobileLabel={null}>
                      <WebhookRow id={h.id} />
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default async function WebhooksPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("org.webhooks");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={2} label="…" />}>
        <Guard need="admin">
          <SettingsNav current="webhooks" />
          <Hooks />
        </Guard>
      </Suspense>
    </>
  );
}
