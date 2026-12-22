import { Card } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-form";
import { Guard } from "@/components/forbidden";
import { type Page, get } from "@/lib/call";
import { formatter } from "@/lib/format";
import { resolveReport } from "../accommodations/actions";

type Props = { params: Promise<{ locale: string }> };
interface Row {
  id: string;
  item_id: string;
  item_version: number;
  reason: string;
  note: string | null;
  status: string;
  created_at: string;
}

async function List() {
  const t = await getTranslations("ops.itemReports");
  const f = formatter(await getLocale());
  const page = await get<Page<Row>>("/v1/ops/item-reports", { status: "open" });
  return (
    <Card>
      {page.items.length === 0 ? (
        <p className="p-6 text-sm text-muted">{t("empty")}</p>
      ) : (
        <Table>
          <THead>
            <TR>
              <TH>{t("item")}</TH>
              <TH>{t("reason.other")}</TH>
              <TH> </TH>
            </TR>
          </THead>
          <TBody>
            {page.items.map((r) => (
              <TR key={r.id}>
                <TD mobileLabel={t("item")} dir="ltr">
                  {r.item_id} v{r.item_version}
                </TD>
                <TD mobileLabel={t("reason.other")}>
                  {t(`reason.${r.reason}` as never)}
                  {r.note ? ` — ${r.note}` : ""} · {f.dateTime(r.created_at)}
                </TD>
                <TD mobileLabel={null}>
                  <span className="flex gap-1">
                    <ActionButton
                      size="sm"
                      action={resolveReport}
                      fields={{ id: r.id, accept: "on", resolution: "accepted" }}
                      success={t("resolved")}
                    >
                      {t("accept")}
                    </ActionButton>
                    <ActionButton
                      size="sm"
                      variant="outline"
                      action={resolveReport}
                      fields={{ id: r.id, resolution: "rejected" }}
                      success={t("resolved")}
                    >
                      {t("reject")}
                    </ActionButton>
                  </span>
                </TD>
              </TR>
            ))}
          </TBody>
        </Table>
      )}
    </Card>
  );
}

export default async function ItemReportsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("ops.itemReports");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={1} label="…" />}>
        <Guard need="ops">
          <List />
        </Guard>
      </Suspense>
    </>
  );
}
