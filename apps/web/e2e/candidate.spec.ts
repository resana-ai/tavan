import { expect, test } from "@playwright/test";
import { expectAccessible, signIn } from "./support";

test.describe("candidate", () => {
  test("signs in, starts a free practice from a test page and lands in the player", async ({ page }) => {
    // The three web and three player profiles share the five-practices-per-person quota.
    // Keep this real practice start independent of the player's own candidate fixtures.
    await signIn(page, "usr_viewer", "/tests/python-basic");
    await page.getByRole("button", { name: /شروع تمرین رایگان|Start free practice/ }).click();
    await page.waitForURL(/\/a\/att_.*\/check/, { timeout: 30_000 });
  });

  test("the candidate pages are accessible", async ({ page }) => {
    await signIn(page, "usr_ali");
    for (const path of ["/dashboard", "/me/attempts", "/me/progress", "/me/badges", "/me/settings"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expectAccessible(page);
    }
  });

  test("a person without an organisation sees no employer or team navigation", async ({ page }) => {
    await signIn(page, "usr_ali");
    await expect(page.getByRole("link", { name: /آزمون‌های سازمان|Assessments/ })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /استودیو|Studio/ })).toHaveCount(0);
  });
});
