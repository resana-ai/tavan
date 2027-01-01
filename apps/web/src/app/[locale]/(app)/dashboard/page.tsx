import { CopilotReview } from "@/components/copilot-review";
import { hiringCopilot } from "@/lib/copilot";
import { io } from "next/cache";
import { ListChecks, Award, BookOpenText, ChartSpline } from "lucide-react";
import { Link as BoardLink } from "@/i18n/navigation";
import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Stat } from "@resana/ui/stat";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { Status } from "@/components/status";
import { BRAND_ID } from "@/lib/constants";
import { type Page, get, getOptional } from "@/lib/call";
import { formatter } from "@/lib/format";
import { getMe } from "@/lib/session";
import type { AttemptRow, BadgeRow, Entitlements, ReviewTask } from "@/lib/types";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "shell" });
  return { title: t("dashboard") };
}

async function badgeCounts() {
  const active = new Set<string>();
  let soon = 0;
  let cursor: string | null | undefined;
  do {
    const page: Page<BadgeRow> = await get("/v1/me/badges", { limit: 100, cursor });
    for (const badge of page.items) {
      if (badge.status !== "active" || active.has(badge.id)) continue;
      active.add(badge.id);
      if (endsWithin(badge.expires_at, 60)) soon++;
    }
    cursor = page.next_cursor;
  } while (cursor);
  return { active: active.size, soon };
}

async function Dashboard() {
  // Resolve Core credentials and per-request IDs within the authenticated request.
  await io();
  const locale = await getLocale();
  const t = await getTranslations("dashboard");
  const a = await getTranslations("attempts");
  const f = formatter(locale);
  const me = await getMe();
  const [ent, attempts, badges, review, assessments] = await Promise.all([
    get<Entitlements>("/v1/me/entitlements"),
    get<AttemptRow[]>("/v1/me/attempts"),
    badgeCounts(),
    me?.can.reviewer ? getOptional<Page<ReviewTask>>("/v1/review-tasks", { status: "open", limit: 100 }) : null,
    me?.can.recruiter ? getOptional<{ total: number }>("/v1/assessments", { status: "active", limit: 1 }) : null,
  ]);
  return (
    <div className="assessment-overview">
      <div className="workspace-intro">
        <PageHeader title={t("title", { name: me?.name ?? "" })} description={t("description")} />
        <ProductFigure panel />
      </div>
      <CopilotReview locale={locale} context={hiringCopilot(me)} />
      <nav className="board-actions" aria-label={locale === "fa" ? "دسترسی سریع" : "Quick actions"}>
        <BoardLink href="/tests">
          <ListChecks aria-hidden />
          {locale === "fa" ? "برنامهٔ آزمون" : "Plan tests"}
        </BoardLink>
        <BoardLink href="/me/badges">
          <Award aria-hidden />
          {locale === "fa" ? "نشان‌ها" : "Badges"}
        </BoardLink>
        <BoardLink href="/me/progress">
          <ChartSpline aria-hidden />
          {locale === "fa" ? "روند پیشرفت" : "My progress"}
        </BoardLink>
        <BoardLink href="/docs">
          <BookOpenText aria-hidden />
          {locale === "fa" ? "راهنمای ارزیابی" : "Assessment guide"}
        </BoardLink>
      </nav>
      <div className="overview-strip">
        <Stat
          icon={<ListChecks aria-hidden />}
          label={t("practiceLeft")}
          value={ent.plus ? "∞" : f.number(ent.practice.remaining)}
          hint={ent.plus ? t("plusNote") : t("resets", { date: f.date(ent.practice.resets_at) })}
        />
        <Stat icon={<ChartSpline aria-hidden />} label={t("attempts")} value={f.number(attempts.length)} />
        <Stat
          icon={<Award aria-hidden />}
          label={t("badges")}
          value={f.number(badges.active)}
          hint={badges.soon ? `${t("expiring")}: ${f.number(badges.soon)}` : undefined}
        />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{t("recent")}</CardTitle>
        </CardHeader>
        <CardContent>
          {attempts.length === 0 ? (
            <EmptyState
              art="search"
              product={BRAND_ID}
              locale={f.locale}
              title={t("nothingYet")}
              description={t("nothingBody")}
              actions={
                <Button asChild>
                  <AppLink href="/tests">{t("browse")}</AppLink>
                </Button>
              }
            />
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>{a("colTitle")}</TH>
                  <TH>{a("colMode")}</TH>
                  <TH>{a("colScore")}</TH>
                  <TH>{a("colStarted")}</TH>
                </TR>
              </THead>
              <TBody>
                {attempts.slice(0, 5).map((row) => (
                  <TR key={row.id}>
                    <TD mobileLabel={a("colTitle")}>
                      <AppLink href={`/me/attempts/${row.id}`} className="font-medium hover:underline">
                        {row.title}
                      </AppLink>
                    </TD>
                    <TD mobileLabel={a("colMode")}>
                      <Badge tone="neutral">{a(`mode.${row.mode}`)}</Badge>
                    </TD>
                    <TD mobileLabel={a("colScore")}>
                      {row.scaled == null ? <Status value={row.status} /> : f.number(Math.round(row.scaled))}
                    </TD>
                    <TD mobileLabel={a("colStarted")}>{f.date(row.started_at)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
      {me?.can.recruiter || me?.can.reviewer ? (
        <section className="mt-5" aria-labelledby="employer-tasks">
          <h2 id="employer-tasks" className="mb-4 text-lg">
            {t("employer")}
          </h2>
          <div className="overview-strip">
            {assessments ? (
              <Stat
                label={t("activeAssessments")}
                value={f.number(assessments.total)}
                hint={
                  <AppLink
                    href="/org/assessments?status=active"
                    className="text-product-fg underline underline-offset-4"
                  >
                    {t("toAssessments")}
                  </AppLink>
                }
              />
            ) : null}
            {review ? (
              <Stat
                label={t("reviewQueue")}
                value={f.number(review.items.length)}
                hint={
                  <AppLink href="/org/review" className="text-product-fg underline underline-offset-4">
                    {t("toReview")}
                  </AppLink>
                }
              />
            ) : null}
          </div>
        </section>
      ) : null}
    </div>
  );
}

const endsWithin = (date: string, days: number) => new Date(date).getTime() - Date.now() < days * 86400_000;

export default async function DashboardPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <Suspense fallback={<SkeletonCards count={3} label="…" />}>
      <Dashboard />
    </Suspense>
  );
}
