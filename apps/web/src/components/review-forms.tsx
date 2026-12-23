"use client";

import { Button } from "@resana/ui/button";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useTranslations } from "next-intl";
import { Refine } from "@/components/refine";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { claimTask, decideAppeal, decideIntegrity, gradeEssay, releaseTask } from "@/lib/review-actions";

export function ClaimButtons({ taskId, status }: { taskId: string; status: string }) {
  const t = useTranslations("review");
  return (
    <div className="flex gap-2">
      {status === "open" || status === "escalated" ? (
        <ActionButton size="sm" action={claimTask} fields={{ id: taskId }}>
          {t("claim")}
        </ActionButton>
      ) : null}
      {status === "claimed" ? (
        <ActionButton size="sm" variant="outline" action={releaseTask} fields={{ id: taskId }}>
          {t("release")}
        </ActionButton>
      ) : null}
    </div>
  );
}

export function EssayGradeForm({
  attemptId,
  itemId,
  criteria,
  hasAi,
}: {
  attemptId: string;
  itemId: string;
  criteria: { id: string; title: string; max: number }[];
  hasAi: boolean;
}) {
  const t = useTranslations("review");
  return (
    <ActionForm action={gradeEssay} success={t("graded")} className="flex flex-col gap-3" aria-label={t("humanGrade")}>
      <input type="hidden" name="attempt_id" value={attemptId} />
      <input type="hidden" name="item_id" value={itemId} />
      <fieldset className="grid gap-3 md:grid-cols-2">
        <legend className="mb-1 text-sm font-medium">{t("rubric")}</legend>
        {criteria.map((c) => (
          <Field key={c.id} label={`${c.title} (0–${c.max})`}>
            <Input name={`score_${c.id}`} inputMode="decimal" ltr />
          </Field>
        ))}
      </fieldset>
      {hasAi ? <CheckboxField name="confirm" label={t("confirm")} /> : null}
      <Field label={t("reason")}>
        <Textarea name="reason" rows={2} maxLength={1000} />
      </Field>
      <div>
        <SubmitButton>{t("saveGrade")}</SubmitButton>
      </div>
    </ActionForm>
  );
}

export function IntegrityDecisionForm({ attemptId }: { attemptId: string }) {
  const t = useTranslations("review");
  return (
    <ActionForm
      action={decideIntegrity}
      success={t("decided")}
      className="flex flex-col gap-3"
      aria-label={t("decide")}
    >
      <input type="hidden" name="attempt_id" value={attemptId} />
      <Field label={t("decide")}>
        <NativeSelect name="decision" defaultValue="cleared">
          {["cleared", "confirmed_violation", "voided"].map((d) => (
            <option key={d} value={d}>
              {t(`decision.${d}`)}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("reason")} required>
        <Textarea name="reason" rows={3} required minLength={5} maxLength={1000} />
      </Field>
      <Refine target="reason" surface="integrity-decision" field="Reason for a decision, read by the candidate" />
      <div>
        <SubmitButton>{t("decide")}</SubmitButton>
      </div>
    </ActionForm>
  );
}

export function AppealDecisionForm({ appealId }: { appealId: string }) {
  const t = useTranslations("review");
  return (
    <ActionForm
      action={decideAppeal}
      success={t("decided")}
      className="flex flex-col gap-3"
      aria-label={t("kind.appeal")}
    >
      <input type="hidden" name="appeal_id" value={appealId} />
      <Field label={t("decide")}>
        <NativeSelect name="outcome" defaultValue="upheld">
          {["upheld", "overturned"].map((d) => (
            <option key={d} value={d}>
              {t(`appealOutcome.${d}`)}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("reason")} required>
        <Textarea name="reason" rows={3} required minLength={5} maxLength={1000} />
      </Field>
      <Refine target="reason" surface="appeal-decision" field="Reason for a decision on an appeal" />
      <div>
        <SubmitButton>{t("decide")}</SubmitButton>
      </div>
    </ActionForm>
  );
}

export { Button };
