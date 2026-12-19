"use client";

import { Alert } from "@resana/ui/alert";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "@/i18n/navigation";

/**
 * The page tavan-web sends people to with the attempt token in the URL fragment (never sent to any server log).
 * It hands the token to this app's own server, which keeps it in an httpOnly cookie, wipes the fragment and moves on.
 */
export function Launcher() {
  const t = useTranslations("launch");
  const router = useRouter();
  const [failed, setFailed] = useState(false);
  const launch = useRef<Promise<string | null> | null>(null);
  useEffect(() => {
    let active = true;
    if (!launch.current) {
      const params = new URLSearchParams(window.location.hash.slice(1));
      const [attempt, token, device] = [params.get("a"), params.get("t"), params.get("d")];
      window.history.replaceState(null, "", window.location.pathname);
      // The first effect consumes the fragment. A second mount must use the same receipt.
      launch.current =
        attempt && token && device
          ? fetch("/api/session", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ attempt, token, device }),
            }).then(
              (response) => (response.ok ? attempt : null),
              () => null,
            )
          : Promise.resolve(null);
    }
    void launch.current.then((attempt) => {
      if (!active) return;
      if (attempt) router.replace(`/a/${attempt}/check` as never);
      else setFailed(true);
    });
    return () => {
      active = false;
    };
  }, [router]);
  return (
    <main id="main" className="mx-auto grid min-h-dvh max-w-md place-items-center px-4 text-center">
      {failed ? <Alert tone="danger">{t("invalid")}</Alert> : <p role="status">{t("title")}</p>}
    </main>
  );
}
