"use client";

import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useTranslations } from "next-intl";
import { Refine } from "@/components/refine";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { continueAttempt, fileAppeal, sendStatement } from "./actions";

export function ContinueForm({ attemptId }: { attemptId: string }) {
  const t = useTranslations("attempt");
  return (
    <ActionForm
      action={continueAttempt}
      onSuccess={(r) => r.data?.url && window.location.assign(r.data.url)}
      aria-label={t("continue")}
    >
      <input type="hidden" name="attempt_id" value={attemptId} />
      <SubmitButton>{t("continue")}</SubmitButton>
      <p className="mt-2 text-xs text-muted">{t("continueHint")}</p>
    </ActionForm>
  );
}

export function StatementForm({ attemptId }: { attemptId: string }) {
  const t = useTranslations("attempt");
  return (
    <ActionForm
      action={sendStatement}
      success={t("statementSent")}
      reset
      className="flex flex-col gap-3"
      aria-label={t("statement")}
    >
      <input type="hidden" name="attempt_id" value={attemptId} />
      <Field label={t("statement")} required>
        <Textarea name="text" required minLength={3} maxLength={3000} />
      </Field>
      <Refine target="text" surface="statement" field="A candidate's own explanation" />
      <SubmitButton>{t("statementSend")}</SubmitButton>
    </ActionForm>
  );
}

export function AppealForm({ attemptId }: { attemptId: string }) {
  const t = useTranslations("attempt");
  return (
    <ActionForm
      action={fileAppeal}
      success={t("appealSent")}
      reset
      className="flex flex-col gap-3"
      aria-label={t("appealTitle")}
    >
      <input type="hidden" name="attempt_id" value={attemptId} />
      <Field label={t("appealKind")}>
        <NativeSelect name="kind" defaultValue="grade">
          <option value="grade">{t("appealGrade")}</option>
          <option value="integrity">{t("appealIntegrity")}</option>
        </NativeSelect>
      </Field>
      <Field label={t("statement")} required>
        <Textarea name="statement" required minLength={5} maxLength={3000} />
      </Field>
      <Refine target="statement" surface="appeal" field="A candidate's appeal" />
      <SubmitButton>{t("appealSend")}</SubmitButton>
    </ActionForm>
  );
}
