import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { describe, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { StartPanel } from "./start-panel";

vi.mock("./actions", () => ({
  checkoutExam: vi.fn(),
  grantDevCredit: vi.fn(),
  startBadgeExam: vi.fn(),
  startPractice: vi.fn(),
}));

function open(locale: "fa" | "en", props: { codeOff?: boolean; hasCredit?: boolean }) {
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en}>
      <StartPanel
        slug="python-basic"
        testId="tst_1"
        priceDisplay="100"
        hasCredit={false}
        signedIn
        devTools
        practiceRemaining={5}
        returnTo="/tests/python-basic"
        {...props}
      />
    </NextIntlClientProvider>,
  );
}

describe("a test with code where running code is not switched on", () => {
  it.each([
    ["fa", fa],
    ["en", en],
  ] as const)("says so in %s and offers practice, no purchase and no start", (locale, words) => {
    open(locale, { codeOff: true, hasCredit: true });
    expect(screen.getByText(words.test.codeOff)).toBeTruthy();
    expect(screen.getByText(words.test.practiceNoCode)).toBeTruthy();
    expect(screen.getAllByRole("button").map((b) => b.textContent)).not.toContain(words.test.start);
    expect(screen.getByRole("button", { name: words.test.practice })).toBeTruthy();
  });
  it("sells every other test as before", () => {
    open("en", {});
    expect(screen.queryByText(en.test.codeOff)).toBeNull();
    expect(screen.getByRole("button", { name: en.test.buy })).toBeTruthy();
  });
});
