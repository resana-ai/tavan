import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { Guard } from "@/components/forbidden";
import { SettingsNav } from "@/components/settings-nav";
import { get } from "@/lib/call";
import { OrgSettingsForm, RoleControls } from "./forms";

type Props = { params: Promise<{ locale: string }> };
interface Member {
  user_id: string;
  name: string;
  core_role: string;
  tavan_roles: string[];
}

async function Members() {
  const t = await getTranslations("org.members");
  const [members, settings] = await Promise.all([
    get<Member[]>("/v1/org/member-roles"),
    get<{
      version: number;
      default_deadline_days: number;
      retention_months: number;
      essay_review_sla_days: number;
      ai_policy_default: string;
      self_review_allowed: boolean;
      accept_badges_default: boolean;
    }>("/v1/org/settings"),
  ]);
  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardContent className="pt-5">
          <Table>
            <THead>
              <TR>
                <TH>{t("member")}</TH>
                <TH>{t("coreRole")}</TH>
                <TH>{t("tavanRoles")}</TH>
              </TR>
            </THead>
            <TBody>
              {members.map((m) => (
                <TR key={m.user_id}>
                  <TD mobileLabel={t("member")}>{m.name}</TD>
                  <TD mobileLabel={t("coreRole")}>{m.core_role}</TD>
                  <TD mobileLabel={t("tavanRoles")}>
                    <RoleControls userId={m.user_id} roles={m.tavan_roles} />
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("settingsTitle")}</CardTitle>
        </CardHeader>
        <CardContent>
          <OrgSettingsForm s={settings} />
        </CardContent>
      </Card>
    </div>
  );
}

export default async function MembersPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("org.members");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={2} label="…" />}>
        <Guard need="admin">
          <SettingsNav current="members" />
          <Members />
        </Guard>
      </Suspense>
    </>
  );
}
