import { expect, test } from "@playwright/test";
import { expectAccessible, signIn } from "./support";

test("the team\'s tools are for Tavan staff only and are accessible", async ({ page }) => {
  await signIn(page, "usr_ali", "/studio");
  await expect(page.getByText(/دسترسی ندارید|do not have access/)).toBeVisible();

  await signIn(page, "usr_ops", "/studio");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expectAccessible(page);
  for (const path of ["/ops/integrity", "/ops/accommodations", "/ops/item-reports"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expectAccessible(page);
  }
});
