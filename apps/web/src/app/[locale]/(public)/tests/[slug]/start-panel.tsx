"use client";

import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { NativeSelect } from "@resana/ui/select";
import { useLocale, useTranslations } from "next-intl";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { SignInHere } from "@/components/sign-in-here";
import { checkoutExam, grantDevCredit, startBadgeExam, startPractice } from "./actions";

/** Practice (free) and the badge exam (paid), with the sign-in the player needs. */
export function StartPanel({
  slug,
  testId,
  priceDisplay,
  hasCredit,
  signedIn,
  devTools,
  practiceRemaining,
  codeOff = false,
  returnTo,
}: {
  slug: string;
  testId: string;
  priceDisplay: string;
  hasCredit: boolean;
  signedIn: boolean;
  devTools: boolean;
  practiceRemaining: number | null;
  codeOff?: boolean;
  returnTo: string;
}) {
  const t = useTranslations("test");
  const locale = useLocale();
  const go = (result: { data?: { url?: string; message?: string } }) => {
    if (result.data?.url) window.location.assign(result.data.url);
  };
  if (!signedIn) {
    return (
      <Card>
        <CardContent className="flex flex-col gap-3 pt-5">
          <SignInHere className="font-semibold text-product-fg hover:underline" returnTo={returnTo}>
            {t("signInToStart")}
          </SignInHere>
          <p className="text-sm text-muted">{t("practiceHint")}</p>
        </CardContent>
      </Card>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader>
          <CardTitle>{t("practice")}</CardTitle>
        </CardHeader>
        <CardContent>
          <ActionForm action={startPractice} onSuccess={go} className="flex flex-col gap-3" aria-label={t("practice")}>
            <input type="hidden" name="slug" value={slug} />
            <input type="hidden" name="locale" value={locale} />
            <Field label={t("feedbackMode")}>
              <NativeSelect name="feedback_mode" defaultValue="per_item">
                <option value="per_item">{t("perItem")}</option>
                <option value="end">{t("atEnd")}</option>
              </NativeSelect>
            </Field>
            <CheckboxField name="simulate" label={t("simulate")} />
            <p className="text-xs text-muted">{codeOff ? t("practiceNoCode") : t("practiceHint")}</p>
            <SubmitButton disabled={practiceRemaining === 0}>{t("practice")}</SubmitButton>
          </ActionForm>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{hasCredit ? t("start") : t("buy")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <p className="text-lg font-bold">{priceDisplay}</p>
          {codeOff ? (
            <Alert tone="info">{t("codeOff")}</Alert>
          ) : hasCredit ? (
            <>
              <Alert tone="success">{t("haveCredit")}</Alert>
              <ActionForm action={startBadgeExam} onSuccess={go} aria-label={t("start")}>
                <input type="hidden" name="test_id" value={testId} />
                <input type="hidden" name="locale" value={locale} />
                <SubmitButton>{t("start")}</SubmitButton>
              </ActionForm>
            </>
          ) : (
            <ActionForm
              action={checkoutExam}
              onSuccess={(result) => {
                if (result.data?.url) window.location.assign(result.data.url);
              }}
              aria-label={t("buy")}
              className="flex flex-col gap-2"
            >
              <input type="hidden" name="test_id" value={testId} />
              <SubmitButton>{t("buy")}</SubmitButton>
              <p className="text-xs text-muted">{t("checkoutUnavailable")}</p>
            </ActionForm>
          )}
          {devTools && !hasCredit && !codeOff ? (
            <ActionForm
              action={grantDevCredit}
              success={t("haveCredit")}
              onSuccess={() => window.location.reload()}
              aria-label={t("devCredit")}
            >
              <input type="hidden" name="test_id" value={testId} />
              <SubmitButton variant="outline" size="sm">
                {t("devCredit")}
              </SubmitButton>
            </ActionForm>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
