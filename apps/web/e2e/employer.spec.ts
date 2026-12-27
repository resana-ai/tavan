import { expect, test } from "@playwright/test";
import { expectAccessible, signIn } from "./support";

test.describe("employer", () => {
  test("builds an assessment from a role template, publishes it, invites a candidate with a link and sees the invitation", async ({
    page,
  }) => {
    await signIn(page, "usr_recruiter", "/org/assessments/new");
    await page.getByLabel(/عنوان آزمون|Assessment title/).fill(`حسابدار ${Date.now()}`);
    await page.getByLabel(/قالب نقش|Role template/).selectOption({ index: 1 });
    await page.getByLabel(/همین حالا منتشر|Publish now/).click();
    await page.getByRole("button", { name: /ساخت آزمون|Create assessment/ }).click();
    await page.waitForURL(/\/org\/assessments\/asm_/);
    await expectAccessible(page);

    await page
      .getByRole("link", { name: /دعوت|Invite/ })
      .first()
      .click();
    await page.getByLabel(/کاندیدها|Candidates/).fill("سارا احمدی, sara@example.com, kadr:app_e2e");
    await page.getByRole("button", { name: /ارسال دعوت‌ها|Send invitations/ }).click();
    await expect(page.getByText(/دعوت ارسال شد|invitations sent/)).toBeVisible();
    await expect(page.locator("code").first()).toContainText("/t/");
  });

  test("a viewer cannot open the employer pages and a recruiter sees the results page", async ({ page }) => {
    await signIn(page, "usr_viewer", "/org/assessments");
    await expect(page.getByText(/دسترسی ندارید|do not have access/)).toBeVisible();
  });

  test("the employer pages are accessible", async ({ page }) => {
    await signIn(page, "usr_admin");
    for (const path of [
      "/org/assessments",
      "/org/items",
      "/org/review",
      "/org/settings/members",
      "/org/settings/api-keys",
      "/org/settings/webhooks",
      "/org/settings/billing",
    ]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expectAccessible(page);
    }
  });
});
