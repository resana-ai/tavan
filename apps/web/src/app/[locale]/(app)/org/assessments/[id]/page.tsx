import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { ColumnChart } from "@resana/ui/chart";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Stat } from "@resana/ui/stat";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { notFound } from "next/navigation";
import { Pager, param } from "@/components/pager";
import { DraftParts } from "./draft-parts";
import { AppLink } from "@/components/app-link";
import { Guard } from "@/components/forbidden";
import { VersionReview } from "@/components/version-review";
import { Status } from "@/components/status";
import { InvitationDelivery } from "@/components/invitation-delivery";
import { optional } from "@/lib/api/server";
import { type Page, call, get, getOptional } from "@/lib/call";
import { formatter } from "@/lib/format";
import type { Assessment, Invitation, PublicLink, Stats } from "@/lib/types";
import { ExtensionRow, InvitationActions, LinkForm, LinkRow, Lifecycle, SettingsForm } from "./detail-forms";

type Search = Promise<Record<string, string | string[] | undefined>>;
type Props = { params: Promise<{ locale: string; id: string }>; searchParams: Search };

async function Detail({ id, search }: { id: string; search: Search }) {
  const cursor = param(await search, "cursor");
  const locale = await getLocale();
  const t = await getTranslations("assessments.detail");
  const c = await getTranslations("common");
  const f = formatter(locale);
  const a = await get<Assessment>(`/v1/assessments/${id}`);
  const draft = a.status === "draft";
  const [stats, invitationResult, links, extensions] = draft
    ? ([null, null, null, null] as const)
    : await Promise.all([
        getOptional<Stats>(`/v1/assessments/${id}/stats`),
        call<Page<Invitation>>("GET", `/v1/assessments/${id}/invitations`, { query: { limit: 50, cursor } }),
        getOptional<PublicLink[] | Page<PublicLink>>(`/v1/assessments/${id}/public-links`),
        getOptional<{ id: string; reason: string; requested_days: number }[]>(
          `/v1/assessments/${id}/extension-requests`,
        ),
      ]);
  const badCursor = !!cursor && !!invitationResult && [400, 422].includes(invitationResult.response.status);
  const invitations = invitationResult && !badCursor ? optional(invitationResult) : null;
  const linkList = Array.isArray(links) ? links : (links?.items ?? []);
  const locked = a.status !== "draft";
  return (
    <>
      <PageHeader
        title={a.title}
        description={
          draft && !a.components.length
            ? locale === "fa"
              ? "بخش‌های آزمون را پیش از انتشار انتخاب کنید."
              : "Choose assessment parts before publishing."
            : t("totalMinutes", { n: f.digits(a.total_minutes) })
        }
        meta={<Status value={a.status} />}
        actions={
          <>
            {!draft && (
              <Button asChild variant="outline">
                <AppLink href={`/org/assessments/${id}/results`}>{t("results")}</AppLink>
              </Button>
            )}
            {a.status === "active" && !a.code_off ? (
              <Button asChild>
                <AppLink href={`/org/assessments/${id}/invite`}>{t("invite")}</AppLink>
              </Button>
            ) : null}
          </>
        }
      />
      <div className="flex flex-col gap-6">
        {a.code_off && a.status !== "archived" ? (
          <Alert tone="warning" title={t("codeOffTitle")}>
            {a.status === "draft" ? t("codeOffDraft") : t("codeOffActive")}
          </Alert>
        ) : null}
        {draft ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("parts")}</CardTitle>
            </CardHeader>
            <CardContent>
              <DraftParts
                key={a.version}
                id={id}
                version={a.version}
                fa={locale === "fa"}
                parts={a.components.map((part) => ({
                  key: "keep:" + part.id,
                  test: part.test_id,
                  minutes: part.minutes,
                  title: (locale === "en" ? part.title_en : "") || part.title || part.id,
                }))}
              />
            </CardContent>
          </Card>
        ) : null}
        {a.publication_review && a.components.length ? (
          <VersionReview review={a.publication_review} components={a.components} />
        ) : null}
        {(!draft || a.components.length > 0) && (
          <Card>
            <CardContent className="pt-5">
              <Lifecycle
                id={id}
                status={a.status}
                reviewKey={a.publication_review?.key}
                blocked={a.code_off || (a.status === "draft" && !a.publication_review?.ready)}
              />
            </CardContent>
          </Card>
        )}
        {stats ? (
          <section aria-label={t("stats")} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label={t("invited")} value={f.number(stats.invited)} />
            <Stat
              label={t("started")}
              value={f.number(stats.started)}
              hint={`${t("startRate")}: ${f.percent(stats.start_rate)}`}
            />
            <Stat
              label={t("completed")}
              value={f.number(stats.completed)}
              hint={`${t("completionRate")}: ${f.percent(stats.completion_rate)}`}
            />
            <Stat
              label={t("avgTime")}
              value={stats.avg_time_s == null ? "—" : f.digits(Math.round(stats.avg_time_s / 60))}
              unit={c("minutes", { n: "" }).trim()}
            />
          </section>
        ) : null}
        {stats && stats.completed > 0 ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("distribution")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ColumnChart
                caption={t("distribution")}
                height={120}
                data={stats.score_distribution.map((v, i) => ({
                  label: f.digits(i * 10),
                  value: v,
                  display: f.number(v),
                }))}
              />
            </CardContent>
          </Card>
        ) : null}
        {!draft && (
          <Card>
            <CardHeader>
              <CardTitle>{t("parts")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="divide-y divide-line">
                {a.components.map((part) => (
                  <li key={part.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <span className="font-medium">{locale === "en" ? (part.title_en ?? part.title) : part.title}</span>
                    <span className="flex items-center gap-2 text-sm text-muted">
                      {part.has_coding ? <Badge tone="info">{"</>"}</Badge> : null}
                      {c("minutes", { n: f.digits(part.minutes) })}
                    </span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}
        <Card>
          <CardHeader>
            <CardTitle>{t("settings")}</CardTitle>
          </CardHeader>
          <CardContent>
            <SettingsForm
              locked={locked}
              s={{
                id,
                version: a.version,
                deadline_days: a.settings.deadline_days,
                randomize: a.settings.randomize,
                before: a.settings.reminders.before_deadline_hours,
                after: a.settings.reminders.after_invite_hours,
                accept: a.settings.accept_badges.length > 0,
              }}
            />
          </CardContent>
        </Card>
        {a.status === "active" ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("links")}</CardTitle>
              <p className="text-sm text-muted">{t("linksHint")}</p>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <LinkForm id={id} />
              <ul>
                {linkList.map((l) => (
                  <LinkRow
                    key={l.id}
                    link={{
                      id: l.id,
                      url: l.url,
                      label: l.label,
                      status: l.status,
                      used: l.max_attempts
                        ? t("linkUsed", { used: f.number(l.used_count ?? 0), max: f.number(l.max_attempts) })
                        : f.number(l.used_count ?? 0),
                    }}
                  />
                ))}
              </ul>
            </CardContent>
          </Card>
        ) : null}
        {extensions && extensions.length ? (
          <Card>
            <CardHeader>
              <CardTitle>{t("extensions")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ul>
                {extensions.map((r) => (
                  <ExtensionRow
                    key={r.id}
                    req={{
                      id: r.id,
                      reason: r.reason,
                      days: c("minutes", { n: "" }).includes("{")
                        ? String(r.requested_days)
                        : `+${f.digits(r.requested_days)}`,
                    }}
                  />
                ))}
              </ul>
            </CardContent>
          </Card>
        ) : null}
        {!draft && (
          <Card>
            <CardHeader>
              <CardTitle>{t("invitations")}</CardTitle>
            </CardHeader>
            <CardContent>
              {badCursor ? (
                <p role="alert">
                  {locale === "fa"
                    ? "این صفحه دیگر معتبر نیست. به صفحهٔ اول برگردید."
                    : "This page has expired. Return to the first page."}
                </p>
              ) : !invitations || invitations.items.length === 0 ? (
                <p className="text-sm text-muted">{t("noInvitations")}</p>
              ) : (
                <Table>
                  <THead>
                    <TR>
                      <TH>{t("candidate")}</TH>
                      <TH>{c("status")}</TH>
                      <TH>{t("channel")}</TH>
                      <TH>{t("deadline")}</TH>
                      <TH>{c("actions")}</TH>
                    </TR>
                  </THead>
                  <TBody>
                    {invitations.items.map((inv) => (
                      <TR key={inv.id}>
                        <TD mobileLabel={t("candidate")}>
                          {inv.candidate?.name ?? inv.id}
                          {inv.external_ref ? (
                            <span className="ms-2 text-xs text-muted" dir="ltr">
                              {inv.external_ref}
                            </span>
                          ) : null}
                        </TD>
                        <TD mobileLabel={c("status")}>
                          <Status value={inv.status} />
                        </TD>
                        <TD mobileLabel={t("channel")}>
                          <InvitationDelivery channel={inv.channel} delivery={inv.delivery} />
                        </TD>
                        <TD mobileLabel={t("deadline")}>{f.date(inv.deadline_at)}</TD>
                        <TD mobileLabel={c("actions")}>
                          <InvitationActions id={inv.id} status={inv.status} />
                        </TD>
                      </TR>
                    ))}
                  </TBody>
                </Table>
              )}
              <Pager path={`/org/assessments/${id}`} params={{ cursor }} next={invitations?.next_cursor} />
            </CardContent>
          </Card>
        )}
      </div>
    </>
  );
}

export default async function AssessmentPage({ params, searchParams }: Props) {
  const { locale, id } = await params;
  if (!/^[A-Za-z0-9_-]+$/.test(id)) notFound();
  setRequestLocale(locale);
  return (
    <Suspense fallback={<SkeletonCards count={3} label="…" />}>
      <Guard need="recruiter">
        <Detail id={id} search={searchParams} />
      </Guard>
    </Suspense>
  );
}
