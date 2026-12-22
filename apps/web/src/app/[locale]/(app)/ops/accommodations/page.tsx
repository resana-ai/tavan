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
import { decideAccommodation } from "./actions";

type Props = { params: Promise<{ locale: string }> };
interface Row {
  id: string;
  attempt_id: string;
  type: string;
  status: string;
  created_at: string;
}

async function List() {
  const t = await getTranslations("ops.accommodations");
  const f = formatter(await getLocale());
  const page = await get<Page<Row>>("/v1/ops/accommodations", { status: "pending" });
  return (
    <Card>
      {page.items.length === 0 ? (
        <p className="p-6 text-sm text-muted">{t("empty")}</p>
      ) : (
        <Table>
          <THead>
            <TR>
              <TH>{t("requested")}</TH>
              <TH>#</TH>
              <TH> </TH>
            </TR>
          </THead>
          <TBody>
            {page.items.map((r) => (
              <TR key={r.id}>
                <TD mobileLabel={t("requested")}>
                  {t(`type.${r.type}` as never)} · {f.dateTime(r.created_at)}
                </TD>
                <TD mobileLabel="#" dir="ltr">
                  {r.attempt_id}
                </TD>
                <TD mobileLabel={null}>
                  <span className="flex gap-1">
                    <ActionButton
                      size="sm"
                      action={decideAccommodation}
                      fields={{ id: r.id, approve: "on" }}
                      success={t("decided")}
                    >
                      {t("approve")}
                    </ActionButton>
                    <ActionButton
                      size="sm"
                      variant="outline"
                      action={decideAccommodation}
                      fields={{ id: r.id }}
                      success={t("decided")}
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

export default async function AccommodationsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("ops.accommodations");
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
