import { cleanup, render, screen } from "@testing-library/react";
import { createTranslator } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { VersionReview } from "./version-review";

let locale: "en" | "fa" = "en";
vi.mock("next-intl/server", () => ({
  getLocale: async () => locale,
  getTranslations: async () =>
    createTranslator({
      locale,
      messages: locale === "en" ? en : fa,
      namespace: "assessments.detail",
    }),
}));
afterEach(cleanup);

it.each(["en", "fa"] as const)(
  "shows changed, removed and unapproved versions before publication in %s",
  async (language) => {
    locale = language;
    const base = { component_id: "c1", id: "Q-1", previous: 1, version: 2, ready: true };
    render(
      await VersionReview({
        components: [{ id: "c1", kind: "items", title: "نگارش", title_en: "Writing", minutes: 10, weight: 1 }],
        review: {
          key: "revision",
          ready: false,
          rows: [
            { ...base, kind: "item" },
            { ...base, kind: "item", id: "Q-2", previous: null, ready: false },
            { ...base, kind: "removed", id: "Q-3", version: null },
          ],
        },
      }),
    );
    const text = (locale === "en" ? en : fa).assessments.detail;
    const first = screen.getByText("Q-1").closest("li");
    expect(first).toHaveTextContent(locale === "en" ? "Writing" : "نگارش");
    expect(first).toHaveTextContent(locale === "en" ? "Previous version 1" : "نسخه‌ی قبلی ۱");
    expect(first).toHaveTextContent(locale === "en" ? "New version 2" : "نسخه‌ی تازه ۲");
    expect(screen.getByText("Q-2").closest("li")).toHaveTextContent(text.pendingVersion);
    expect(screen.getByText("Q-3").closest("li")).toHaveTextContent(text.removedVersion);
    expect(screen.getByText(text.versionProtection)).toBeVisible();
    expect(screen.getByText(text.unreadyVersion)).toBeVisible();
  },
);
