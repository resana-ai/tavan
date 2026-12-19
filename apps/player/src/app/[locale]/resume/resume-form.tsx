"use client";

import { Languages, Play } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { ProductIcon } from "@resana/ui/product-icon";
import { useState, useSyncExternalStore, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import { resumeWithCode } from "@/lib/start-actions";

type Locale = "fa" | "en";
type Copy = Record<"title" | "description" | "attempt" | "code" | "go" | "failed" | "name" | "noScript", string>;
const subscribeHydration = () => () => undefined;

export function ResumeForm({ initial, labels }: { initial: Locale; labels: Record<Locale, Copy> }) {
  const [locale, setLocale] = useState(initial);
  const t = labels[locale];
  const fa = locale === "fa";
  const router = useRouter();
  const [attempt, setAttempt] = useState("");
  const [code, setCode] = useState("");
  const [failed, setFailed] = useState(false);
  const [pending, start] = useTransition();
  // A language switch must be able to keep the two private inputs in this form.
  const ready = useSyncExternalStore(
    subscribeHydration,
    () => true,
    () => false,
  );

  function changeLanguage() {
    const next = fa ? "en" : "fa";
    // A navigation would remount this form. Keep both private fields only in memory.
    const { search, hash } = window.location;
    window.history.replaceState(null, "", (fa ? "/en/resume" : "/resume") + search + hash);
    document.documentElement.setAttribute("lang", next);
    document.documentElement.setAttribute("dir", fa ? "ltr" : "rtl");
    document.title = labels[next].name;
    setLocale(next);
  }

  return (
    <main
      id="main"
      lang={locale}
      dir={fa ? "rtl" : "ltr"}
      className="resume-page mx-auto flex max-w-md flex-col gap-4 px-4 py-6"
    >
      <header className="mb-4 flex items-center justify-between gap-3 border-b border-line pb-4">
        <span className="flex items-center gap-2 font-bold">
          <ProductIcon product="tavan" size={32} />
          {t.name}
        </span>
        <button
          type="button"
          onClick={changeLanguage}
          disabled={!ready || pending}
          className="inline-flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-control px-2 text-sm font-medium hover:bg-surface-2"
          lang="en"
          dir="ltr"
        >
          <Languages aria-hidden className="size-4" />
          {fa ? "English" : "Persian"}
        </button>
      </header>
      <h1 aria-live="polite" className="text-2xl font-bold">
        {t.title}
      </h1>
      <noscript>
        <p>{t.noScript}</p>
        <a
          href={fa ? "/en/resume" : "/resume"}
          lang="en"
          hrefLang={fa ? "en" : "fa"}
          className="inline-flex min-h-11 min-w-11 items-center underline"
        >
          {fa ? "English" : "Persian"}
        </a>
      </noscript>
      <p className="text-muted">{t.description}</p>
      <form
        className="flex flex-col gap-4"
        aria-label={t.title}
        onSubmit={(event) => {
          event.preventDefault();
          if (!ready || pending) return;
          start(async () => {
            const result = await resumeWithCode(attempt, code);
            if (result.ok) router.push(`/a/${result.attemptId}/s/0/q/0` as never, { locale });
            else setFailed(true);
          });
        }}
      >
        <Field label={t.attempt} required>
          <Input
            disabled={!ready}
            className="h-11"
            ltr
            value={attempt}
            onChange={(event) => setAttempt(event.target.value)}
            required
            placeholder="att_…"
          />
        </Field>
        <Field label={t.code} required>
          <Input
            disabled={!ready}
            className="h-11"
            ltr
            inputMode="numeric"
            autoComplete="one-time-code"
            value={code}
            onChange={(event) => setCode(event.target.value)}
            required
            maxLength={7}
          />
        </Field>
        {failed ? <Alert tone="danger">{t.failed}</Alert> : null}
        <Button type="submit" className="min-h-11" disabled={!ready} loading={pending}>
          <Play aria-hidden /> {t.go}
        </Button>
      </form>
    </main>
  );
}
