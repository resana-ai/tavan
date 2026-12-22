import { Card, CardContent } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { get } from "@/lib/call";
import { saveSettings } from "./actions";

type Props = { params: Promise<{ locale: string }> };
interface Settings {
  practice_feedback_mode: string;
  badge_default_visibility: string;
  notification_channels: string[];
  plus: boolean;
  version: number;
}

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "settings" });
  return { title: t("title") };
}

async function Form() {
  const t = await getTranslations("settings");
  const s = await get<Settings>("/v1/me/settings");
  return (
    <Card>
      <CardContent className="pt-5">
        <ActionForm
          action={saveSettings}
          success={t("saved")}
          className="flex max-w-xl flex-col gap-4"
          aria-label={t("title")}
        >
          <input type="hidden" name="version" value={s.version} />
          <Field label={t("feedback")}>
            <NativeSelect name="practice_feedback_mode" defaultValue={s.practice_feedback_mode}>
              <option value="per_item">{t("perItem")}</option>
              <option value="end">{t("end")}</option>
            </NativeSelect>
          </Field>
          <Field label={t("visibility")}>
            <NativeSelect name="badge_default_visibility" defaultValue={s.badge_default_visibility}>
              {["public", "link", "private"].map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">{t("channels")}</legend>
            {["email", "in_app", "sms", "telegram", "bale", "push"].map((c) => (
              <CheckboxField
                key={c}
                name="channels"
                value={c}
                label={t(`channel.${c}`)}
                defaultChecked={s.notification_channels.includes(c)}
              />
            ))}
          </fieldset>
          <p className="text-sm text-muted">
            {t("plus")}: {s.plus ? t("plusOn") : t("plusOff")}
          </p>
          <div>
            <SubmitButton>{t("title")}</SubmitButton>
          </div>
        </ActionForm>
      </CardContent>
    </Card>
  );
}

export default async function SettingsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("settings");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={1} label="…" />}>
        <Form />
      </Suspense>
    </>
  );
}
