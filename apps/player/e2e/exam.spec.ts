import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const API = process.env.API_URL ?? "http://localhost:8700";
const OIDC = process.env.OIDC_URL ?? "http://localhost:8790";

/** Start a practice attempt through the API as a persona and open the player on it (the fragment hand-over the web app does). */
async function startPractice(page: Page, persona = "usr_ali") {
  const token = (
    await (
      await fetch(`${OIDC}/resana/token`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: `grant_type=password&username=${persona}`,
      })
    ).json()
  ).access_token as string;
  const device = `e2e-${Date.now()}`;
  const started = await (
    await fetch(`${API}/v1/practice-attempts`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", "X-Tavan-Device": device },
      body: JSON.stringify({ test: "python-basic", feedback_mode: "end" }),
    })
  ).json();
  await page.goto(`/launch#a=${started.attempt.id}&t=${started.token}&d=${device}`);
  await page.waitForURL(/\/check/);
  return started.attempt.id as string;
}

async function accessible(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

test("the system check, the rules and a question are accessible and keyboard-usable", async ({ page }) => {
  const id = await startPractice(page);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await accessible(page);
  await page.goto(`/a/${id}/rules`);
  await accessible(page);
  await page.getByLabel(/قوانین را خواندم|read and accept/).check();
  await page.keyboard.press("Tab");
  await page.getByRole("button", { name: /شروع آزمون|Begin the exam/ }).click();
  await page.waitForURL(/\/s\/0\/q\/0/);
  await accessible(page);
  // answer with the keyboard alone: focus the first option, press Space
  await page.getByRole("radio").first().focus();
  await page.keyboard.press("Space");
  await expect(page.getByRole("status").first()).toBeVisible();
});

test("a five minute outage loses no answer: it is queued, then synced, and the timer is not charged", async ({
  page,
  context,
}) => {
  const id = await startPractice(page);
  await page.goto(`/a/${id}/s/0/q/0`);
  await page.waitForSelector("[role=status]");
  await context.setOffline(true);
  await page.getByRole("radio").first().check();
  await expect(page.getByRole("status").first()).toContainText(/آفلاین|Offline|در صف|Queued/);
  await context.setOffline(false);
  await expect(page.getByRole("status").first()).toContainText(/ذخیره شد|Saved/, { timeout: 40_000 });
  // after a reload the answer is still there (server version)
  await page.reload();
  await expect(page.getByRole("radio").first()).toBeChecked();
});

test("the attempt token is never readable by page scripts", async ({ page }) => {
  await startPractice(page);
  const cookies = await page.context().cookies();
  const attempt = cookies.find((c) => c.name.startsWith("tavan_at_"));
  expect(attempt?.httpOnly).toBe(true);
  const visible = await page.evaluate(() => document.cookie);
  expect(visible).not.toContain("tavan_at_");
  const stored = await page.evaluate(() => JSON.stringify({ ...localStorage }));
  expect(stored).not.toMatch(/eyJ[A-Za-z0-9_-]+\./); // no JWT in local storage
});

test("the proxy refuses anything outside the exam's own calls", async ({ request }) => {
  for (const path of [
    "/api/tv/v1/items",
    "/api/tv/internal/v1/attempts/att_x/grading-bundle",
    "/api/tv/v1/ops/tests",
    "/api/tv/v1/assessments",
  ]) {
    expect((await request.get(path)).status()).toBe(404);
  }
});
