"use client";

import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { addWebhook, deleteWebhook, testWebhook } from "../actions";

const EVENTS = ["tavan.invitation.status_changed", "tavan.attempt.completed", "tavan.attempt.scored"];

export function WebhookForm() {
  const t = useTranslations("org.webhooks");
  return (
    <ActionForm action={addWebhook} success={t("added")} reset className="flex flex-col gap-3" aria-label={t("add")}>
      <Field label={t("url")} required>
        <Input name="url" type="url" ltr required placeholder="https://ats.example.com/hooks/tavan" />
      </Field>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t("events")}</legend>
        {EVENTS.map((e) => (
          <CheckboxField
            key={e}
            name="events"
            value={e}
            label={t(`event.${e.replaceAll(".", "_")}` as never)}
            defaultChecked
          />
        ))}
      </fieldset>
      <div>
        <SubmitButton>{t("add")}</SubmitButton>
      </div>
    </ActionForm>
  );
}

export function WebhookRow({ id }: { id: string }) {
  const t = useTranslations("org.webhooks");
  return (
    <span className="flex gap-1">
      <ActionButton size="sm" variant="outline" action={testWebhook} fields={{ id }} success={t("tested")}>
        {t("test")}
      </ActionButton>
      <ActionButton size="sm" variant="ghost" action={deleteWebhook} fields={{ id }} success={t("removed")}>
        {t("remove")}
      </ActionButton>
    </span>
  );
}
