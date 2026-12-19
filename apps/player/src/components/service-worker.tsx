"use client";

import { useEffect } from "react";
import { useLocale } from "next-intl";
import { forgetPractice } from "@/lib/offline/practice-recovery";

/** Registers the small service worker that keeps the exam shell and its scripts available when the connection drops. */
export function ServiceWorker() {
  const locale = useLocale();
  useEffect(() => {
    // A new sign-in, handoff or different page retires the previous preview
    // across tabs. The actual unsent answer queue is never erased here.
    if (!/\/(?:s\/\d+\/q\/\d+|offline)$/.test(location.pathname)) forgetPractice();
    if ("serviceWorker" in navigator && location.protocol !== "file:") {
      void navigator.serviceWorker
        .register("/sw.js", { scope: "/" })
        .then(() => navigator.serviceWorker.ready)
        .then(({ active }) => {
          if (navigator.onLine) active?.postMessage({ type: "prepare", locale });
        })
        .catch(() => undefined);
    }
  }, [locale]);
  return null;
}
