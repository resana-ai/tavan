"use client";

import { MessageSquareText } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import { latin } from "@/lib/form";
import { loadChallenge, sendPublicOtp, startFromPublicLink } from "@/lib/start-actions";

export function PublicForm({ token, signedIn }: { token: string; signedIn: boolean }) {
  const t = useTranslations("publicLink");
  const l = useTranslations("landing");
  const c = useTranslations("common");
  const locale = useLocale();
  const router = useRouter();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [otpId, setOtpId] = useState("");
  const [code, setCode] = useState("");
  const [challenge, setChallenge] = useState<{ question: string; token: string } | null>(null);
  const [challengeMissing, setChallengeMissing] = useState(false);
  const [answer, setAnswer] = useState("");
  const [consent, setConsent] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const ready =
    consent &&
    (signedIn || Boolean(otpId && /^\d{4,8}$/.test(code) && !challengeMissing && (!challenge || answer.trim())));
  const reload = async () => {
    setAnswer("");
    const current = await loadChallenge(token).catch(() => null);
    setChallenge(current);
    setChallengeMissing(!current);
    setError(current ? null : t("retry"));
  };
  const submit = () => {
    if (!ready || pending) return;
    start(async () => {
      setError(null);
      setMessage(null);
      try {
        const r = await startFromPublicLink(token, {
          locale,
          name,
          phone,
          otpId,
          code,
          shareResult: true,
          ...(challenge ? { captchaToken: challenge.token, captchaAnswer: answer } : {}),
        });
        if (r.ok) return router.push(`/a/${r.attemptId}/check` as never);
        if (r.captchaRequired && !signedIn) return await reload();
        setError(r.title ?? (r.status ? t("closed") : t("retry")));
      } catch {
        setError(t("retry"));
      }
    });
  };
  return (
    <form
      className="flex flex-col gap-4"
      aria-label={t("title")}
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <p className="text-sm text-muted">{t("oneAttempt")}</p>
      <Field label={t("name")}>
        <Input
          disabled={pending}
          maxLength={120}
          value={name}
          onChange={(e) => setName(e.target.value)}
          autoComplete="name"
        />
      </Field>
      {signedIn ? null : (
        <>
          <Field label={t("phone")}>
            <Input
              disabled={pending}
              ltr
              inputMode="tel"
              maxLength={32}
              value={phone}
              onChange={(e) => {
                setPhone(latin(e.target.value));
                setOtpId("");
                setCode("");
                setAnswer("");
                setChallenge(null);
                setChallengeMissing(false);
                setError(null);
                setMessage(null);
              }}
              autoComplete="tel"
              placeholder="09…"
            />
          </Field>
          <div>
            <Button
              type="button"
              variant="outline"
              loading={pending}
              disabled={phone.length < 10}
              onClick={() =>
                start(async () => {
                  setMessage(null);
                  try {
                    const r = await sendPublicOtp(token, phone);
                    if (r.ok && r.otpId) {
                      setOtpId(r.otpId);
                      setCode("");
                      setMessage(t("codeSent"));
                      setError(null);
                    } else setError(r.title ?? t("retry"));
                  } catch {
                    setError(t("retry"));
                  }
                })
              }
            >
              <MessageSquareText aria-hidden /> {t("sendCode")}
            </Button>
          </div>
          {otpId ? (
            <Field label={t("code")}>
              <Input
                disabled={pending}
                ltr
                inputMode="numeric"
                autoComplete="one-time-code"
                value={code}
                onChange={(e) => setCode(latin(e.target.value))}
                maxLength={8}
              />
            </Field>
          ) : null}
          {challenge ? (
            <Field label={t("captcha")} hint={<bdi dir="ltr">{challenge.question}</bdi>}>
              <Input
                disabled={pending}
                ltr
                inputMode="numeric"
                autoComplete="off"
                value={answer}
                onChange={(e) => setAnswer(latin(e.target.value))}
              />
            </Field>
          ) : null}
          {challengeMissing ? (
            <Button type="button" variant="outline" loading={pending} onClick={() => start(reload)}>
              {c("retry")}
            </Button>
          ) : null}
          {/* a full page load: the route handler redirects to "Sign in with Resana" */}
          <a
            className="text-sm font-medium text-product-fg hover:underline"
            href={`/api/auth/login?returnTo=${encodeURIComponent(`${locale === "en" ? "/en" : ""}/p/${token}`)}`}
          >
            {c("signIn")}
          </a>
        </>
      )}
      <CheckboxField
        disabled={pending}
        label={t("consent")}
        checked={consent}
        onCheckedChange={(v) => setConsent(v === true)}
      />
      {message ? <Alert tone="success">{message}</Alert> : null}
      {error ? <Alert tone="danger">{error}</Alert> : null}
      <Button type="submit" loading={pending} disabled={!ready}>
        {l("start")}
      </Button>
    </form>
  );
}
