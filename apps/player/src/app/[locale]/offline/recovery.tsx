"use client";

import { CloudOff, RefreshCw } from "lucide-react";
import { Button } from "@resana/ui/button";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { digits } from "@/components/exam-chrome";
import { currentPractice, pendingPractice, watchReconnection } from "@/lib/offline/practice-recovery";
import { openStore } from "@/lib/offline/store";

/** A read-only preview. Rejoining always loads the original URL from the server,
 * so the attempt cookie, device, status and deadline are checked before sync. */
export function Recovery() {
  const t = useTranslations("recovery");
  const locale = useLocale();
  const [answer, setAnswer] = useState<Awaited<ReturnType<typeof pendingPractice>>>(null);
  useEffect(() => {
    const path = window.location.pathname;
    if (!/^\/(?:en\/)?a\/att_[a-zA-Z0-9]+\/s\/\d+\/q\/\d+$/.test(path)) return;
    let active = true;
    let expiry: ReturnType<typeof setTimeout> | undefined;
    const forget = () => {
      active = false;
      setAnswer(null);
    };
    const recheck = () => {
      if (!currentPractice(path)) forget();
    };
    const resume = () => {
      forget();
      window.location.reload();
    };
    window.addEventListener("storage", recheck);
    window.addEventListener("pageshow", recheck);
    const stop = watchReconnection(resume);
    if (currentPractice(path)) {
      void openStore()
        .then((store) => pendingPractice(store, path))
        .then((item) => {
          if (!active || !item || item.generation !== currentPractice(path)?.generation) return;
          setAnswer(item);
          expiry = setTimeout(forget, Math.max(0, item.until - Date.now()));
        })
        .catch(() => {
          /* Reconnection is always available, even without storage. */
        });
    }
    return () => {
      active = false;
      clearTimeout(expiry);
      window.removeEventListener("storage", recheck);
      window.removeEventListener("pageshow", recheck);
      stop();
    };
  }, []);
  return (
    <main id="main" className="mx-auto flex max-w-xl flex-col gap-5 px-4 py-12">
      <p className="flex items-center gap-2 font-medium">
        <CloudOff aria-hidden />
        {t("offline")}
      </p>
      <h1 className="text-2xl font-bold">
        {answer ? t("device", { n: digits(answer.question, locale) }) : t("resume")}
      </h1>
      {answer ? (
        <section className="grid gap-3 rounded-lg border border-line p-4" aria-label={t("preview")}>
          <p className="text-muted" role="status">
            {t("pending")}
          </p>
          {answer.options.map((checked, i) => (
            <label key={i} className="flex items-center gap-3">
              <input type={answer.single ? "radio" : "checkbox"} checked={checked} disabled readOnly />
              {t("option", { n: digits(i + 1, locale) })}
            </label>
          ))}
          {answer.text != null ? (
            <p className="whitespace-pre-wrap break-words" dir="auto">
              {answer.text}
            </p>
          ) : null}
        </section>
      ) : null}
      <p>{t("help")}</p>
      <Button className="self-start" onClick={() => window.location.reload()}>
        <RefreshCw aria-hidden />
        {t("retry")}
      </Button>
    </main>
  );
}
