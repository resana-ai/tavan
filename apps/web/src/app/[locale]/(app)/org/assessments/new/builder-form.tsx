"use client";

import { Plus } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { toast } from "@resana/ui/toast";
import { Button } from "@resana/ui/button";
import { useLocale, useTranslations } from "next-intl";
import { useRef, useState, useTransition } from "react";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { useRouter } from "@/i18n/navigation";
import { formatter } from "@/lib/format";
import { timingValue } from "../timing";
import { createAssessment, suggestFromJob } from "./actions";

export interface Choice {
  id: string;
  title: string;
  minutes: number;
}

/** The assessment builder: a role template or ticked library tests, optionally suggested from a job ad. */
export function BuilderForm({ templates, tests }: { templates: { id: string; title: string }[]; tests: Choice[] }) {
  const t = useTranslations("assessments.builder");
  const a = useTranslations("assessments");
  const locale = useLocale();
  const router = useRouter();
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [pending, start] = useTransition();
  const revision = useRef(0);
  function invalidateSuggestion() {
    revision.current += 1;
  }
  const [maxMinutes, setMaxMinutes] = useState("60");
  const f = formatter(locale);
  const total = tests.filter((x) => ticked.has(x.id)).reduce((sum, x) => sum + x.minutes, 0);
  const cap = timingValue("max_minutes", maxMinutes);
  const over = cap != null && total > cap;
  const toggle = (id: string, on: boolean) => {
    invalidateSuggestion();
    setTicked((prev) => {
      const next = new Set(prev);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  };
  const suggest = (form: HTMLFormElement | null) => {
    if (!form) return;
    const current = ++revision.current;
    const data = new FormData();
    data.set("job_text", (form.elements.namedItem("job_text") as HTMLTextAreaElement).value);
    data.set("locale", locale);
    start(async () => {
      const result = await suggestFromJob(data);
      if (revision.current !== current) {
        toast({ title: t("changedDuringSuggestion"), tone: "info" });
        return;
      }
      if (!result.ok) {
        toast({ title: result.error.title, tone: "danger" });
        return;
      }
      const ids = [...new Set(result.data?.test_ids ?? [])].filter((id) => tests.some((test) => test.id === id));
      if (ids.length) {
        setTicked(new Set(ids));
        toast({ title: t("suggested", { n: f.digits(ids.length) }), tone: "success" });
      } else toast({ title: t("noSuggestion"), tone: "info" });
    });
  };
  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>{t("fromJob")}</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              suggest(e.currentTarget);
            }}
            className="flex flex-col gap-3"
            aria-label={t("fromJob")}
          >
            <Field label={t("fromJobHint")}>
              <Textarea
                name="job_text"
                rows={4}
                required
                minLength={20}
                maxLength={20000}
                onChange={invalidateSuggestion}
              />
            </Field>
            <div>
              <Button type="submit" variant="outline" loading={pending}>
                <Plus aria-hidden /> {t("suggest")}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
      <ActionForm
        action={createAssessment}
        success={t("created")}
        onSuccess={(r) => router.push(`/org/assessments/${r.data?.id ?? ""}` as never)}
        className="flex flex-col gap-6"
        aria-label={t("title")}
      >
        <Card>
          <CardContent className="grid gap-4 pt-5 md:grid-cols-2">
            <Field label={t("name")} required>
              <Input name="title" required minLength={3} maxLength={200} />
            </Field>
            <Field label={t("template")}>
              <NativeSelect name="role_template_id" defaultValue="" onChange={invalidateSuggestion}>
                <option value="">{t("noTemplate")}</option>
                {templates.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.title}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <Field label={t("maxMinutes")}>
              <Input
                name="max_minutes"
                inputMode="numeric"
                ltr
                value={maxMinutes}
                onChange={(e) => setMaxMinutes(e.target.value)}
              />
            </Field>
            <Field label={t("aiPolicy")}>
              <NativeSelect name="ai_policy" defaultValue="not_allowed">
                <option value="not_allowed">{a("ai.not_allowed")}</option>
                <option value="allowed_with_disclosure">{a("ai.allowed_with_disclosure")}</option>
              </NativeSelect>
            </Field>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("tests")}</CardTitle>
            <p className="text-sm text-muted">{t("testsHint")}</p>
          </CardHeader>
          <CardContent>
            <ul className="grid gap-2 md:grid-cols-2">
              {tests.map((x) => (
                <li key={x.id}>
                  <CheckboxField
                    name="test_ids"
                    value={x.id}
                    label={`${x.title} (${x.minutes})`}
                    checked={ticked.has(x.id)}
                    onCheckedChange={(v) => toggle(x.id, v === true)}
                  />
                </li>
              ))}
            </ul>
            {ticked.size ? (
              <p
                className={over ? "mt-3 text-sm text-danger-fg" : "mt-3 text-sm text-muted"}
                role={over ? "alert" : undefined}
              >
                {over
                  ? t("overCap", { total: f.digits(total), max: f.digits(cap) })
                  : t("selectedTotal", { total: f.digits(total) })}
              </p>
            ) : null}
          </CardContent>
        </Card>
        <CheckboxField name="publish" label={t("publish")} />
        <div>
          <SubmitButton>{t("create")}</SubmitButton>
        </div>
      </ActionForm>
    </div>
  );
}
