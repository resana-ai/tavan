import { getTranslations } from "next-intl/server";
import { AppLink } from "@/components/app-link";

/** The four pages of the organisation's settings as one row of links. */
export async function SettingsNav({ current }: { current: "members" | "api-keys" | "webhooks" | "billing" }) {
  const t = await getTranslations("shell");
  const links = [
    ["members", t("members")],
    ["api-keys", t("apiKeys")],
    ["webhooks", t("webhooks")],
    ["billing", t("billing")],
  ] as const;
  return (
    <nav aria-label={t("navigation")} className="mb-6 flex flex-wrap gap-2 border-b border-line pb-2">
      {links.map(([key, label]) => (
        <AppLink
          key={key}
          href={`/org/settings/${key}`}
          aria-current={key === current ? "page" : undefined}
          className={`rounded-md px-3 py-1.5 text-sm font-medium ${key === current ? "bg-product-soft text-product-fg" : "text-muted hover:bg-surface-2"}`}
        >
          {label}
        </AppLink>
      ))}
    </nav>
  );
}
