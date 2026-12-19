"use client";

import { LogIn, Undo2 } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { CheckboxField } from "@resana/ui/checkbox";
import { ConfirmDialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import { requestExtension, startFromInvitation, withdrawInvitation } from "@/lib/start-actions";

export function LandingForm({
  token,
  org,
  signedIn,
  status,
  canWithdraw,
  extensionRequested,
}: {
  token: string;
  org: string;
  signedIn: boolean;
  status: string;
  canWithdraw: boolean;
  extensionRequested: boolean;
}) {
  const t = useTranslations("landing");
  const c = useTranslations("common");
  const locale = useLocale();
  const router = useRouter();
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [withdrawn, setWithdrawn] = useState(false);
  const [asking, setAsking] = useState(false);
  const [withdrawFailed, setWithdrawFailed] = useState(false);
  const [pending, start] = useTransition();
  if (status === "withdrawn" || withdrawn) return <Alert tone="info">{t("withdrawn")}</Alert>;
  if (!signedIn) {
    return (
      <Alert tone="info" title={c("signIn")}>
        <p className="mb-3">{t("noAccount")}</p>
        {/* a full page load: the route handler redirects to "Sign in with Resana" */}
        <Button asChild>
          <a href={`/api/auth/login?returnTo=${encodeURIComponent(`${locale === "en" ? "/en" : ""}/t/${token}`)}`}>
            <LogIn aria-hidden /> {c("signIn")}
          </a>
        </Button>
      </Alert>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <CheckboxField
        disabled={pending}
        label={t("consent", { org })}
        description={t("consentHint")}
        checked={consent}
        onCheckedChange={(v) => setConsent(v === true)}
      />
      {error ? <Alert tone="danger">{error}</Alert> : null}
      {note ? <Alert tone="success">{note}</Alert> : null}
      <div className="flex flex-wrap gap-3">
        <Button
          disabled={!consent}
          loading={pending}
          onClick={() =>
            start(async () => {
              setError(null);
              try {
                const result = await startFromInvitation(token, locale, true, false);
                if (result.ok) router.push(`/a/${result.attemptId}/check` as never);
                else setError(result.title ?? (result.status ? t("expired") : t("failed")));
              } catch {
                setError(t("failed"));
              }
            })
          }
        >
          {t("start")}
        </Button>
        {canWithdraw ? (
          <ConfirmDialog
            open={asking}
            onOpenChange={(v) => {
              if (!pending) {
                setAsking(v);
                setWithdrawFailed(false);
              }
            }}
            trigger={
              <Button variant="ghost" disabled={pending}>
                <Undo2 aria-hidden /> {t("withdraw")}
              </Button>
            }
            title={t("withdraw")}
            description={
              <>
                {t("withdrawConfirm")}
                {withdrawFailed ? (
                  <span className="mt-3 block text-danger-fg" role="alert">
                    {t("failed")}
                  </span>
                ) : null}
              </>
            }
            confirmLabel={t("withdraw")}
            cancelLabel={c("cancel")}
            tone="danger"
            loading={pending}
            onConfirm={() =>
              start(async () => {
                setWithdrawFailed(false);
                try {
                  if (await withdrawInvitation(token)) {
                    setWithdrawn(true);
                    router.refresh();
                  } else setWithdrawFailed(true);
                } catch {
                  setWithdrawFailed(true);
                }
              })
            }
          />
        ) : null}
      </div>
      {!extensionRequested && !note ? (
        <details className="rounded-md border border-line p-3">
          <summary className="cursor-pointer text-sm font-medium">{t("extension")}</summary>
          <div className="mt-3 flex flex-col gap-3">
            <Field label={t("extensionReason")}>
              <Textarea
                disabled={pending}
                maxLength={500}
                rows={2}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
            </Field>
            <div>
              <Button
                variant="outline"
                size="sm"
                disabled={pending || reason.trim().length < 3}
                onClick={() =>
                  start(async () => {
                    setError(null);
                    try {
                      if (await requestExtension(token, reason.trim())) setNote(t("extensionSent"));
                      else setError(t("failed"));
                    } catch {
                      setError(t("failed"));
                    }
                  })
                }
              >
                {t("extension")}
              </Button>
            </div>
          </div>
        </details>
      ) : null}
    </div>
  );
}
