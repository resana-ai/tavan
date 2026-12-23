import { Alert } from "@resana/ui/alert";
import { getTranslations } from "next-intl/server";
import { getMe, type Me } from "@/lib/session";

type Capability = keyof Me["can"] | "ops";

/** The page's content when the person holds the capability, otherwise a plain "no access" notice (the API refuses anyway). */
export async function Guard({ need, children }: { need: Capability; children: React.ReactNode }) {
  const me = await getMe();
  const ok = need === "ops" ? me?.ops : me?.can[need];
  if (ok) return <>{children}</>;
  const t = await getTranslations("errors");
  return (
    <Alert tone="warning" title={t("forbidden")}>
      {t("notFoundBody")}
    </Alert>
  );
}
