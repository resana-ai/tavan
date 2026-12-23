import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { FilterBar } from "@/components/filter-bar";
import { Pager, param } from "@/components/pager";
import { Status } from "@/components/status";
import { ReviewPanel } from "@/components/review-panel";
import { BRAND_ID } from "@/lib/constants";
import { type Page, get } from "@/lib/call";
import { formatter } from "@/lib/format";
import type { ReviewTask } from "@/lib/types";

type Search = Record<string, string | string[] | undefined>;

/** The queue of human reviews (essays, integrity, appeals) with the chosen task's evidence beside it. */
export async function ReviewQueue({ path, kinds, search }: { path: string; kinds: string[]; search: Promise<Search> }) {
  const query = await search;
  const t = await getTranslations("review");
  const f = formatter(await getLocale());
  const kind = param(query, "kind");
  const status = param(query, "status") ?? "open";
  const page = await get<Page<ReviewTask>>("/v1/review-tasks", {
    kind,
    status,
    cursor: param(query, "cursor"),
    limit: 25,
  });
  const items = page.items.filter((task) => kinds.includes(task.kind));
  const selected = param(query, "task");
  const href = (id: string) => `${path}?${new URLSearchParams({ ...(kind ? { kind } : {}), status, task: id })}`;
  return (
    <>
      <FilterBar
        selects={[
          { name: "kind", label: t("allKinds"), options: kinds.map((k) => ({ value: k, label: t(`kind.${k}`) })) },
          {
            name: "status",
            label: t("allStatuses"),
            options: ["open", "claimed", "escalated", "done"].map((v) => ({
              value: v,
              label: t.has(`kind.${v}`) ? v : v,
            })),
          },
        ]}
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <Card>
          {items.length === 0 ? (
            <EmptyState
              art="inbox"
              product={BRAND_ID}
              locale={f.locale}
              title={t("empty")}
              description={t("emptyBody")}
            />
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>{t("open")}</TH>
                  <TH>{t("due")}</TH>
                  <TH> </TH>
                </TR>
              </THead>
              <TBody>
                {items.map((task) => (
                  <TR key={task.id} className={selected === task.id ? "bg-product-soft" : undefined}>
                    <TD>
                      <Badge tone="neutral">{t(`kind.${task.kind}` as never)}</Badge> <Status value={task.status} />
                    </TD>
                    <TD>{f.dateTime(task.due_at)}</TD>
                    <TD>
                      <AppLink href={href(task.id)} className="text-product-fg hover:underline">
                        {t("open")}
                      </AppLink>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
          <Pager path={path} params={query} next={page.next_cursor} />
        </Card>
        {selected ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("open")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ReviewPanel taskId={selected} />
            </CardContent>
          </Card>
        ) : null}
      </div>
    </>
  );
}
