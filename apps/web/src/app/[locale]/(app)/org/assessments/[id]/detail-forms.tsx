"use client";

import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { CopyButton } from "@resana/ui/copy-button";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { useLocale, useTranslations } from "next-intl";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { useRouter } from "@/i18n/navigation";
import {
  archiveAssessment,
  closeLink,
  createLink,
  decideExtension,
  duplicateAssessment,
  invitationAction,
  previewAssessment,
  publishAssessment,
  saveSettings,
} from "./actions";

export interface SettingsView {
  id: string;
  version: number;
  deadline_days: number;
  randomize: boolean;
  before: number | null;
  after: number | null;
  accept: boolean;
}

export function SettingsForm({ s, locked }: { s: SettingsView; locked: boolean }) {
  const t = useTranslations("assessments.detail");
  return (
    <ActionForm
      action={saveSettings}
      success={t("saved")}
      className="grid gap-4 md:grid-cols-2"
      aria-label={t("settings")}
    >
      <input type="hidden" name="id" value={s.id} />
      <input type="hidden" name="version" value={s.version} />
      {locked ? <input type="hidden" name="locked" value="true" /> : null}
      <Field label={t("deadlineDays")}>
        <Input name="deadline_days" inputMode="numeric" ltr defaultValue={s.deadline_days} />
      </Field>
      <Field label={t("remindBefore")}>
        <Input name="before_deadline_hours" inputMode="numeric" ltr defaultValue={s.before ?? 24} />
      </Field>
      <Field label={t("remindAfter")}>
        <Input name="after_invite_hours" inputMode="numeric" ltr defaultValue={s.after ?? ""} />
      </Field>
      <div className="flex flex-col justify-end gap-3">
        <CheckboxField name="randomize" label={t("randomize")} defaultChecked={s.randomize} disabled={locked} />
        <CheckboxField name="accept_badges" label={t("acceptBadges")} defaultChecked={s.accept} disabled={locked} />
      </div>
      {locked ? <p className="text-xs text-muted md:col-span-2">{t("lockedNote")}</p> : null}
      <div className="md:col-span-2">
        <SubmitButton>{t("settings")}</SubmitButton>
      </div>
    </ActionForm>
  );
}

export function Lifecycle({
  id,
  status,
  blocked = false,
  reviewKey,
}: {
  id: string;
  status: string;
  blocked?: boolean;
  reviewKey?: string;
}) {
  const t = useTranslations("assessments.detail");
  const locale = useLocale();
  const router = useRouter();
  return (
    <div className="flex flex-wrap items-center gap-2">
      {status === "draft" ? (
        <ActionButton
          disabled={blocked || !reviewKey}
          action={publishAssessment}
          fields={{ id, reviewKey: reviewKey ?? "" }}
          success={t("published")}
          confirm={{ title: t("publishConfirm"), description: t("publishBody"), label: t("publish") }}
        >
          {t("publish")}
        </ActionButton>
      ) : null}
      {status === "active" ? (
        <ActionButton
          variant="outline"
          action={archiveAssessment}
          fields={{ id }}
          success={t("archived")}
          confirm={{ title: t("archiveConfirm"), description: t("archiveBody"), label: t("archive"), tone: "danger" }}
        >
          {t("archive")}
        </ActionButton>
      ) : null}
      <ActionButton
        variant="outline"
        action={async (f) => {
          const r = await duplicateAssessment(f);
          if (r.ok && r.data) router.push(`/org/assessments/${r.data.id}` as never);
          return r;
        }}
        fields={{ id }}
        success={t("duplicated")}
      >
        {t("duplicate")}
      </ActionButton>
      <ActionButton
        variant="outline"
        action={async (f) => {
          const r = await previewAssessment(f);
          if (r.ok && r.data) window.location.assign(r.data.url);
          return r;
        }}
        fields={{ id, locale }}
      >
        {t("preview")}
      </ActionButton>
    </div>
  );
}

export function LinkForm({ id }: { id: string }) {
  const t = useTranslations("assessments.detail");
  return (
    <ActionForm
      action={createLink}
      success={t("linkCreated")}
      reset
      className="grid gap-3 md:grid-cols-4"
      aria-label={t("links")}
    >
      <input type="hidden" name="id" value={id} />
      <Field label={t("linkLabel")}>
        <Input name="label" maxLength={80} />
      </Field>
      <Field label={t("linkMax")}>
        <Input name="max_attempts" inputMode="numeric" ltr defaultValue="100" />
      </Field>
      <div className="flex items-end pb-2">
        <CheckboxField name="require_otp" label={t("linkOtp")} />
      </div>
      <div className="flex items-end">
        <SubmitButton>{t("linkCreate")}</SubmitButton>
      </div>
    </ActionForm>
  );
}

export function LinkRow({
  link,
}: {
  link: { id: string; url: string; label?: string | null; used: string; status: string };
}) {
  const t = useTranslations("assessments.detail");
  return (
    <li className="flex flex-wrap items-center gap-2 border-b border-line py-2 text-sm">
      <span className="font-medium">{link.label || link.id}</span>
      <span className="text-muted">{link.used}</span>
      <code dir="ltr" className="min-w-0 flex-1 truncate text-xs">
        {link.url}
      </code>
      <CopyButton text={link.url} label={t("linkCreate")} />
      {link.status === "active" ? (
        <ActionButton size="sm" variant="ghost" action={closeLink} fields={{ id: link.id }}>
          {t("linkClose")}
        </ActionButton>
      ) : null}
    </li>
  );
}

export function InvitationActions({ id, status }: { id: string; status: string }) {
  const t = useTranslations("assessments.detail");
  if (["completed", "withdrawn", "cancelled"].includes(status)) return null;
  return (
    <span className="flex flex-wrap gap-1">
      <ActionButton
        size="sm"
        variant="ghost"
        action={invitationAction}
        fields={{ id, action: "resend" }}
        success={t("done")}
      >
        {t("resend")}
      </ActionButton>
      <ActionButton
        size="sm"
        variant="ghost"
        action={invitationAction}
        fields={{ id, action: "extend" }}
        success={t("done")}
      >
        {t("extend")}
      </ActionButton>
      <ActionButton
        size="sm"
        variant="ghost"
        action={invitationAction}
        fields={{ id, action: "cancel" }}
        success={t("done")}
      >
        {t("cancel")}
      </ActionButton>
    </span>
  );
}

export function ExtensionRow({ req }: { req: { id: string; reason: string; days: string } }) {
  const t = useTranslations("assessments.detail");
  return (
    <li className="flex flex-wrap items-center gap-3 border-b border-line py-2 text-sm">
      <span className="flex-1">
        {req.reason} <span className="text-muted">({req.days})</span>
      </span>
      <ActionButton size="sm" action={decideExtension} fields={{ id: req.id, approve: "on" }} success={t("done")}>
        {t("approve")}
      </ActionButton>
      <ActionButton size="sm" variant="outline" action={decideExtension} fields={{ id: req.id }} success={t("done")}>
        {t("reject")}
      </ActionButton>
    </li>
  );
}

export { Card, CardContent, CardHeader, CardTitle, Button };
