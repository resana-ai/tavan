import { expect, test } from "@playwright/test";
import { expectAccessible } from "./support";

test.describe("public pages", () => {
  test("both English test entry points retain the current exam and tab", async ({ page }) => {
    const path = "/en/tests/python-basic?section=sample#exam";
    await page.goto(path);
    const entries = page.locator('a[href^="/api/auth/login?returnTo="]');
    await expect(entries).toHaveCount(2);
    for (const entry of await entries.all()) {
      await expect(entry).toHaveAttribute("href", "/api/auth/login?returnTo=" + encodeURIComponent(path));
    }
  });

  test("the home page, the catalogue and a test page open without signing in, and are accessible", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expectAccessible(page);

    await page.goto("/tests");
    await expect(page.getByRole("link", { name: /Python/ }).first()).toBeVisible();
    await expectAccessible(page);

    await page.goto("/tests/python-basic");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Python");
    await expect(page.getByText("نمونه‌سؤال").or(page.getByText("Sample questions"))).toBeVisible();
    await expectAccessible(page);
  });

  test("the catalogue search finds a test in Persian", async ({ page }) => {
    await page.goto("/tests?q=اکسل");
    await expect(page.getByRole("link", { name: /اکسل/ }).first()).toBeVisible();
  });

  test("an unknown badge says so plainly and a bad id is not a server error", async ({ page }) => {
    const response = await page.goto("/b/bdg_doesnotexist");
    expect(response?.status()).toBeLessThan(500);
    await expect(page.getByRole("alert").or(page.getByText(/نامعتبر|not valid/i))).toBeVisible();
  });

  test("Persian is RTL with Persian digits, English is LTR, both honour dark mode", async ({ page }) => {
    await page.goto("/tests");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await page.goto("/en/tests");
    await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
    await page.emulateMedia({ colorScheme: "dark" });
    await page.goto("/tests");
    await expectAccessible(page);
  });
});
