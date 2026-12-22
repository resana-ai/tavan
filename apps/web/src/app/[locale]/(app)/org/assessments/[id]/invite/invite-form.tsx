"use client";

import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { CopyButton } from "@resana/ui/copy-button";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Refine } from "@/components/refine";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { formatter } from "@/lib/format";
import { type InviteSummary, inviteCandidates, inviteFromCsv } from "./actions";

function Channel({ defaultValue = "link" }: { defaultValue?: string }) {
  const t = useTranslations("assessments.invite");
  return (
    <Field label={t("channel")}>
      <NativeSelect name="channel" defaultValue={defaultValue}>
        {["email", "sms", "telegram", "bale", "link"].map((c) => (
          <option key={c} value={c}>
            {t(`channels.${c}`)}
          </option>
        ))}
      </NativeSelect>
    </Field>
  );
}

export function InviteForms({ id }: { id: string }) {
  const t = useTranslations("assessments.invite");
  const f = formatter(useLocale());
  const [summary, setSummary] = useState<InviteSummary | null>(null);
  const done = (r: { data?: InviteSummary }) => setSummary(r.data ?? null);
  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>{t("title")}</CardTitle>
        </CardHeader>
        <CardContent>
          <ActionForm
            action={inviteCandidates}
            onSuccess={done}
            className="flex flex-col gap-4"
            aria-label={t("title")}
          >
            <input type="hidden" name="id" value={id} />
            <div className="grid gap-4 md:grid-cols-2">
              <Channel />
              <Field label={t("deadline")}>
                <Input name="deadline_days" inputMode="numeric" ltr placeholder="7" />
              </Field>
            </div>
            <Field label={t("rows")} hint={t("rowsHint")} required>
              <Textarea name="rows" rows={6} required dir="auto" />
            </Field>
            <Field label={t("message")}>
              <Textarea name="message" rows={2} maxLength={500} />
            </Field>
            <Refine target="message" surface="invitation" field="Message that invites a candidate to a test" />
            <div>
              <SubmitButton>{t("send")}</SubmitButton>
            </div>
          </ActionForm>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("csv")}</CardTitle>
          <p className="text-sm text-muted">{t("csvHint")}</p>
        </CardHeader>
        <CardContent>
          <ActionForm action={inviteFromCsv} onSuccess={done} className="flex flex-col gap-4" aria-label={t("csv")}>
            <input type="hidden" name="id" value={id} />
            <Channel />
            <Field label={t("csv")}>
              <Input type="file" name="file" accept=".csv,text/csv" required />
            </Field>
            <div>
              <SubmitButton>{t("csvSend")}</SubmitButton>
            </div>
          </ActionForm>
        </CardContent>
      </Card>
      {summary ? (
        <Alert
          tone={summary.skipped.length ? "warning" : "success"}
          title={t("sentSummary", { sent: f.digits(summary.sent), skipped: f.digits(summary.skipped.length) })}
        >
          {summary.remaining != null ? <p>{t("remaining", { n: f.digits(summary.remaining) })}</p> : null}
          {summary.skipped.length ? (
            <ul className="mt-2 list-inside list-disc">
              {summary.skipped.map((s, i) => (
                <li key={i}>
                  {s.name ?? s.row}: {s.reason}
                </li>
              ))}
            </ul>
          ) : null}
          {summary.links.length ? (
            <div className="mt-3">
              <p className="font-semibold">{t("links")}</p>
              <ul>
                {summary.links.map((l) => (
                  <li key={l.link} className="flex items-center gap-2">
                    <span>{l.name}</span>
                    <code dir="ltr" className="truncate text-xs">
                      {l.link}
                    </code>
                    <CopyButton text={l.link} label={l.name} />
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </Alert>
      ) : null}
    </div>
  );
}
