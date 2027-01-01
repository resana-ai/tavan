import { Children, isValidElement, Suspense, type ReactElement, type ReactNode } from "react";
import { screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { Pager } from "@/components/pager";
import { MESSAGES, renderUI, translator } from "@/test/intl";
import DashboardPage from "./dashboard/page";
import BadgesPage from "./me/badges/page";

const server = vi.hoisted(() => ({ get: vi.fn(), optional: vi.fn(), locale: "en" as "fa" | "en" }));
vi.mock("next/cache", () => ({ io: async () => undefined }));
vi.mock("@/lib/call", () => ({ get: server.get, getOptional: server.optional }));
vi.mock("@/lib/session", () => ({ getMe: async () => ({ name: "Sam", can: { recruiter: true, reviewer: false } }) }));
vi.mock("@/components/copilot-review", () => ({ CopilotReview: () => null }));
vi.mock("@/lib/copilot", () => ({ hiringCopilot: () => null }));
vi.mock("@/components/product-figure", () => ({ ProductFigure: () => null }));
vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
vi.mock("next-intl/server", () => ({
  setRequestLocale: vi.fn(),
  getLocale: async () => server.locale,
  getTranslations: async (namespace: string) => translator(namespace, server.locale),
}));

// Resolve the page's async content on the server side, before rendering the resulting elements in jsdom.
type View = ReactElement<{ children: ReactNode }>;
async function content(page: View) {
  const boundary =
    page.type === Suspense
      ? page
      : Children.toArray(page.props.children).find((child) => isValidElement(child) && child.type === Suspense);
  if (!isValidElement<{ children: ReactElement }>(boundary)) throw new Error("Missing page content");
  const slot = boundary.props.children;
  const load = slot.type as (props: unknown) => Promise<View>;
  return load(slot.props);
}

function card(id: string, status = "active") {
  return {
    id,
    status,
    name_en: "Writing",
    name_fa: "نگارش",
    level: "advanced",
    issued_at: "2026-10-01T10:00:00Z",
    expires_at: "2028-10-01T10:00:00Z",
    visibility: "private",
    verify_url: "/b/" + id,
  };
}

beforeEach(() => {
  server.get.mockReset();
  server.optional.mockReset();
});

it.each(["en", "fa"] as const)(
  "passes the wallet cursor through and exposes both navigation links in %s",
  async (locale) => {
    server.locale = locale;
    server.get.mockResolvedValue({ items: [card("badge")], next_cursor: "later" });
    const props = { params: Promise.resolve({ locale }), searchParams: Promise.resolve({ cursor: "after" }) };
    const view = await content(await BadgesPage(props));
    expect(server.get).toHaveBeenCalledWith("/v1/me/badges", { limit: 50, cursor: "after" });
    const pager = Children.toArray(view.props.children).find((node) => isValidElement(node) && node.type === Pager);
    if (!isValidElement<Parameters<typeof Pager>[0]>(pager)) throw new Error("The wallet has no navigation");
    const links = await Pager(pager.props);
    if (!links) throw new Error("Expected a next and a first link");
    renderUI(links, locale);
    const t = MESSAGES[locale].common;
    expect(screen.getByRole("link", { name: t.nextPage })).toHaveAttribute("href", "/me/badges?cursor=later");
    expect(screen.getByRole("link", { name: t.firstPage })).toHaveAttribute("href", "/me/badges");
  },
);

it.each(["en", "fa"] as const)(
  "counts active badges on later pages and uses the full assessment total in %s",
  async (locale) => {
    server.locale = locale;
    server.get.mockImplementation(async (path: string, query?: { cursor?: string }) => {
      if (path === "/v1/me/entitlements") return { plus: true };
      if (path === "/v1/me/attempts") return [];
      if (path !== "/v1/me/badges") throw new Error("Unexpected request");
      if (query?.cursor === "more") return { items: [card("last")], next_cursor: null };
      return { items: [card("first"), card("revoked", "revoked")], next_cursor: "more" };
    });
    server.optional.mockResolvedValue({ total: 139, items: [{ id: "one" }], next_cursor: "page2" });
    const view = await content(await DashboardPage({ params: Promise.resolve({ locale }) }));
    renderUI(view, locale);
    const t = MESSAGES[locale].dashboard;
    const stat = (label: string) => screen.getByText(label).closest('[data-slot="stat"]');
    expect(stat(t.activeAssessments)).toHaveTextContent(locale === "en" ? "139" : "۱۳۹");
    expect(stat(t.badges)).toHaveTextContent(locale === "en" ? "2" : "۲");
    expect(screen.getByRole("link", { name: t.toAssessments })).toHaveAttribute(
      "href",
      "/org/assessments?status=active",
    );
  },
);
