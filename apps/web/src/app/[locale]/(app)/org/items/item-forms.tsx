"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useFormatter, useTranslations } from "next-intl";
import { Sparkles, Upload } from "lucide-react";
import { useState } from "react";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { aiDraft, createItem, importItems, itemAction, type ImportSummary } from "./actions";

export function ItemForm() {
  const t = useTranslations("items");
  const [type, setType] = useState("mcq_single");
  const choice = type === "mcq_single" || type === "mcq_multi";
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const answer = choice ? "choices" : type;
  const value = drafts[answer] ?? "";
  const edit = (next: string) => setDrafts((current) => ({ ...current, [answer]: next }));
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("form.title")}</CardTitle>
      </CardHeader>
      <CardContent onResetCapture={() => setDrafts({})}>
        <ActionForm
          action={createItem}
          success={t("form.created")}
          reset
          className="grid gap-4 md:grid-cols-2"
          aria-label={t("form.title")}
        >
          <Field label={t("form.type")}>
            <NativeSelect name="type" value={type} onChange={(e) => setType(e.target.value)}>
              {["mcq_single", "mcq_multi", "numeric", "short", "essay"].map((k) => (
                <option key={k} value={k}>
                  {t(`type.${k}`)}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label={t("form.skill")}>
            <Input name="skill" defaultValue="general" ltr />
          </Field>
          <Field label={t("form.body")} required className="md:col-span-2">
            <Textarea name="body_md" rows={3} required />
          </Field>
          {choice || type === "essay" ? (
            <Field label={t(type === "essay" ? "form.criteria" : "form.options")} className="md:col-span-2">
              <Textarea name="options" rows={4} dir="auto" value={value} onChange={(e) => edit(e.target.value)} />
            </Field>
          ) : null}
          {type === "numeric" || type === "short" ? (
            <Field label={t("form.key")}>
              <Input name="key" value={value} onChange={(e) => edit(e.target.value)} />
            </Field>
          ) : null}
          <Field label={t("form.explanation")}>
            <Input name="explanation_md" />
          </Field>
          <Field label={t("form.alt")}>
            <Input name="alt_text" />
          </Field>
          <div className="md:col-span-2">
            <SubmitButton>{t("form.create")}</SubmitButton>
          </div>
        </ActionForm>
      </CardContent>
    </Card>
  );
}

export function ItemActions({ id, status, selfReview }: { id: string; status: string; selfReview: boolean }) {
  const t = useTranslations("items");
  return (
    <span className="flex flex-wrap gap-1">
      {status === "draft" ? (
        <ActionButton
          size="sm"
          variant="ghost"
          action={itemAction}
          fields={{ id, action: "submit-review" }}
          success={t("done")}
        >
          {t("submit")}
        </ActionButton>
      ) : null}
      {status === "draft" || status === "active" ? (
        <ActionButton size="sm" variant="ghost" action={itemAction} fields={{ id, action: "bias-lint" }}>
          {t("lint")}
        </ActionButton>
      ) : null}
      {status === "in_review" ? (
        <>
          <ActionButton
            size="sm"
            variant="ghost"
            action={itemAction}
            fields={{ id, action: "approve", ...(selfReview ? { self: "on" } : {}) }}
            success={t("done")}
          >
            {selfReview ? t("selfReview") : t("approve")}
          </ActionButton>
          <ActionButton
            size="sm"
            variant="ghost"
            action={itemAction}
            fields={{ id, action: "reject" }}
            success={t("done")}
          >
            {t("reject")}
          </ActionButton>
        </>
      ) : null}
      {status === "active" ? (
        <ActionButton
          size="sm"
          variant="ghost"
          action={itemAction}
          fields={{ id, action: "retire" }}
          success={t("done")}
        >
          {t("retire")}
        </ActionButton>
      ) : null}
    </span>
  );
}

export function ImportForm() {
  const t = useTranslations("items.import");
  const f = useFormatter();
  const [report, setReport] = useState<ImportSummary>();
  return (
    <ActionForm
      action={importItems}
      onSuccess={(result) => setReport(result.data)}
      reset
      className="flex min-w-0 flex-wrap items-end gap-3"
      aria-label={t("title")}
    >
      <Field label={t("title")} hint={t("hint")}>
        <Input type="file" name="file" accept=".csv,text/csv" required onChange={() => setReport(undefined)} />
      </Field>
      <SubmitButton variant="outline">
        <Upload aria-hidden />
        {t("run")}
      </SubmitButton>
      {report && (
        <div role="status" className="basis-full text-sm">
          <p>{t("summary", { ok: f.number(report.ok), bad: f.number(report.bad) })}</p>
          {report.failedRows.length > 0 && (
            <p className="wrap-anywhere">
              {t("retry", { rows: report.failedRows.map((n) => f.number(n)).join(", ") })}
            </p>
          )}
        </div>
      )}
    </ActionForm>
  );
}

export function AiDraftForm({ assessments }: { assessments: { id: string; title: string }[] }) {
  const t = useTranslations("items.aiDraft");
  const f = useFormatter();
  const [made, setMade] = useState<number>();
  return (
    <ActionForm
      action={async (data) => {
        setMade(undefined);
        return aiDraft(data);
      }}
      onSuccess={(r) => setMade(r.data?.made)}
      className="grid gap-3 md:grid-cols-4"
      aria-label={t("title")}
    >
      <Field label={t("assessment")}>
        <NativeSelect name="assessment_id">
          {assessments.map((a) => (
            <option key={a.id} value={a.id}>
              {a.title}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("skill")}>
        <Input name="skill" defaultValue="general" ltr />
      </Field>
      <Field label={t("count")}>
        <Input name="count" inputMode="numeric" ltr defaultValue="5" />
      </Field>
      <div className="flex items-end">
        <SubmitButton variant="outline">
          <Sparkles aria-hidden />
          {t("run")}
        </SubmitButton>
      </div>
      <p className="text-xs text-muted md:col-span-4">{t("review")}</p>
      {made !== undefined && (
        <p role="status" className="text-sm md:col-span-4">
          {t("made", { n: f.number(made) })}
        </p>
      )}
    </ActionForm>
  );
}

export { CheckboxField };
