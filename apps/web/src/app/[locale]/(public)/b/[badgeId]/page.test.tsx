import { render, screen } from "@testing-library/react";
import { createTranslator } from "next-intl";
import { beforeEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import BadgeVerifyPage from "./page";

const { call } = vi.hoisted(() => ({ call: vi.fn() }));
vi.mock("@/lib/call", () => ({ call }));
vi.mock("@/components/public-shell", () => ({
  PublicShell: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("next-intl/server", () => ({
  getLocale: async () => "en",
  setRequestLocale: () => undefined,
  getTranslations: async (namespace: "badge") => createTranslator({ locale: "en", messages: en, namespace }),
}));

const params = Promise.resolve({ locale: "en", badgeId: "bdg_1" });
beforeEach(() => call.mockReset());

it("says a badge is not valid only when the server says there is no such badge", async () => {
  call.mockResolvedValue({ response: new Response(null, { status: 404 }) });
  render(await BadgeVerifyPage({ params }));
  expect(screen.getByText(en.badge.invalid)).toBeInTheDocument();
});

it.each([429, 500, 503])("goes to the error page on an outage (%i), never to 'not valid'", async (status) => {
  call.mockResolvedValue({ response: new Response(null, { status }) });
  await expect(BadgeVerifyPage({ params })).rejects.toThrow();
});
