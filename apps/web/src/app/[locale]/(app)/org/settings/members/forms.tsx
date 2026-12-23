"use client";

import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useTranslations } from "next-intl";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { grantRole, revokeRole, saveOrgSettings } from "../actions";

export function RoleControls({ userId, roles }: { userId: string; roles: string[] }) {
  const t = useTranslations("org.members");
  return (
    <div className="flex flex-wrap items-center gap-2">
      {roles.map((r) => (
        <ActionButton
          key={r}
          size="sm"
          variant="outline"
          action={revokeRole}
          fields={{ user_id: userId, role: r }}
          success={t("removed")}
        >
          {t(r as "author")} ✕
        </ActionButton>
      ))}
      <ActionForm action={grantRole} success={t("granted")} className="flex items-center gap-1" aria-label={t("grant")}>
        <input type="hidden" name="user_id" value={userId} />
        <NativeSelect name="role" aria-label={t("grant")} defaultValue="author">
          {["author", "reviewer"]
            .filter((r) => !roles.includes(r))
            .map((r) => (
              <option key={r} value={r}>
                {t(r as "author")}
              </option>
            ))}
        </NativeSelect>
        <SubmitButton size="sm" variant="ghost">
          {t("grant")}
        </SubmitButton>
      </ActionForm>
    </div>
  );
}

export function OrgSettingsForm({
  s,
}: {
  s: {
    version: number;
    default_deadline_days: number;
    retention_months: number;
    essay_review_sla_days: number;
    ai_policy_default: string;
    self_review_allowed: boolean;
    accept_badges_default: boolean;
  };
}) {
  const t = useTranslations("org.members");
  const a = useTranslations("assessments");
  return (
    <ActionForm
      action={saveOrgSettings}
      success={t("saved")}
      className="grid gap-4 md:grid-cols-2"
      aria-label={t("settingsTitle")}
    >
      <input type="hidden" name="version" value={s.version} />
      <Field label={t("deadline")}>
        <Input name="default_deadline_days" inputMode="numeric" ltr defaultValue={s.default_deadline_days} />
      </Field>
      <Field label={t("retention")}>
        <Input name="retention_months" inputMode="numeric" ltr defaultValue={s.retention_months} />
      </Field>
      <Field label={t("sla")}>
        <Input name="essay_review_sla_days" inputMode="numeric" ltr defaultValue={s.essay_review_sla_days} />
      </Field>
      <Field label={t("aiPolicy")}>
        <NativeSelect name="ai_policy_default" defaultValue={s.ai_policy_default}>
          <option value="not_allowed">{a("ai.not_allowed")}</option>
          <option value="allowed_with_disclosure">{a("ai.allowed_with_disclosure")}</option>
        </NativeSelect>
      </Field>
      <CheckboxField name="accept_badges_default" label={t("acceptBadges")} defaultChecked={s.accept_badges_default} />
      <CheckboxField name="self_review_allowed" label={t("selfReview")} defaultChecked={s.self_review_allowed} />
      <div className="md:col-span-2">
        <SubmitButton>{t("settingsTitle")}</SubmitButton>
      </div>
    </ActionForm>
  );
}
