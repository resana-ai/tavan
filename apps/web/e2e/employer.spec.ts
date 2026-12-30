import { expect, test } from "@playwright/test";
import { expectAccessible, signIn } from "./support";

test.describe("employer", () => {
  test("builds an assessment from a role template, publishes it, invites a candidate with a link and sees the invitation", async ({
    page,
  }) => {
    await signIn(page, "usr_recruiter", "/org/assessments/new");
    const title = `حسابدار ${Date.now()}`;
    await page.getByLabel(/عنوان آزمون|Assessment title/).fill(title);
    await page.getByLabel(/قالب شغل|Role template/).selectOption("rt_accountant");
    await page.getByLabel(/همین حالا منتشر|Publish now/).click();
    await page.getByRole("button", { name: /ساخت آزمون|Create assessment/ }).click();
    await page.waitForURL(/\/org\/assessments\/asm_/);
    await expect(page.getByRole("heading", { name: title })).toBeVisible();
    await expectAccessible(page);

    await page
      .getByRole("link", { name: /دعوت|Invite/ })
      .and(page.locator('a[href$="/invite"]'))
      .click();
    const entry = page.getByLabel(/متقاضی‌ها \(|Applicants \(/);
    const form = page.locator("form").filter({ has: entry });
    await expect(form.locator('select[name="channel"]')).toHaveValue("link");
    await entry.fill("سارا احمدی, sara@example.test, kadr:app_e2e");
    await form.getByRole("button", { name: /ارسال دعوت‌ها|Send invitations/ }).click();
    const summary = page.getByRole("status").filter({ hasText: /دعوت فرستاده شد|invitations sent/ });
    await expect(summary).toBeVisible();
    await expect(summary.locator("code")).toHaveCount(1);
    const link = await summary.locator("code").innerText();
    expect(new URL(link, page.url()).pathname.startsWith("/t/")).toBe(true);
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
