import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const API = process.env.API_URL ?? "http://localhost:8700";
const OIDC = process.env.OIDC_URL ?? "http://localhost:8790";

/** Start a practice attempt through the API as a persona and open the player on it (the fragment hand-over the web app does). */
async function startPractice(page: Page, persona = "usr_ali", locale: "en" | "fa" = "fa", simulate = false) {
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
  const response = await fetch(`${API}/v1/practice-attempts`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", "X-Tavan-Device": device },
    body: JSON.stringify({ test: "python-basic", feedback_mode: "end", locale, simulate_exam: simulate }),
  });
  expect(response.status).toBe(201);
  const started = await response.json();
  await page.goto(`${locale === "en" ? "/en" : ""}/launch#a=${started.attempt.id}&t=${started.token}&d=${device}`);
  await page.waitForURL(/\/check/);
  await expect(page.locator("html")).toHaveAttribute("lang", locale);
  return started.attempt.id as string;
}

async function accessible(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

async function enterQuestions(page: Page, keyboard: boolean) {
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  if (keyboard) await accessible(page);
  await page.locator('main a[href$="/rules"]').press("Enter");
  await page.waitForURL(/\/rules$/);
  const agree = page.getByRole("checkbox", { name: /قوانین را خواندم|read and accept/ });
  await expect(agree).toBeVisible();
  if (keyboard) await accessible(page);
  await agree.press("Space");
  await expect(agree).toBeChecked();
  const begin = page.getByRole("button", { name: /شروع آزمون|Begin the exam/ });
  await expect(begin).toBeEnabled();
  await page.keyboard.press("Tab");
  await expect(begin).toBeFocused();
  await page.keyboard.press("Enter");
  await page.waitForURL(/\/s\/0\/q\/0$/);
  // The practice bank is shuffled. An accessible free-text answer is as
  // valid a first item as a single- or multiple-choice question.
  const answer = page
    .locator("main fieldset input[type=radio],main fieldset input[type=checkbox]")
    .or(page.getByRole("textbox", { name: /پاسخ شما|Your answer/ }))
    .first();
  const status = page.locator('header [role="status"][aria-live="polite"]');
  await expect(answer).toBeEnabled();
  await expect(status).toHaveText(/ذخیره روی سرور|Saved on server/);
  const choice = await answer.evaluate((el) => el.matches("input[type=radio], input[type=checkbox]"));
  const enterAnswer = async () => {
    await answer.focus();
    await expect(answer).toBeFocused();
    await page.keyboard.press(choice ? "Space" : "7");
  };
  const expectAnswer = async () => {
    if (choice) await expect(answer).toBeChecked();
    else await expect(answer).toHaveValue("7");
  };
  return { enterAnswer, expectAnswer, status };
}

function savedAnswer(page: Page, id: string) {
  return page.waitForResponse(
    (r) =>
      r.request().method() === "PUT" &&
      new URL(r.url()).pathname.includes("/" + id + "/responses/") &&
      r.status() === 200,
    { timeout: 40_000 },
  );
}

test("the system check, the rules and a question are accessible and keyboard-usable", async ({ page }, info) => {
  const id = await startPractice(page, "usr_maryam", info.project.name.endsWith("-en") ? "en" : "fa");
  const { enterAnswer, expectAnswer, status } = await enterQuestions(page, true);
  await accessible(page);
  await Promise.all([savedAnswer(page, id), enterAnswer()]);
  await expectAnswer();
  await expect(status).toHaveText(/ذخیره روی سرور|Saved on server/);
});

test("a timed practice retains a queued answer, restores it on reload and credits the outage", async ({
  page,
  context,
}, info) => {
  // A normal heartbeat is 10s. The server credits a disconnect once the
  // additional 25s grace has elapsed. Keep a 5-minute rehearsal available.
  const outage = process.env.TAVAN_LONG_OUTAGE === "1" ? 300 : 45;
  test.setTimeout((outage + 85) * 1000);
  const id = await startPractice(page, "usr_nophone", info.project.name.endsWith("-en") ? "en" : "fa", true);
  const { enterAnswer, expectAnswer, status } = await enterQuestions(page, false);
  const timer = page.getByLabel(/زمان باقی‌مانده|Time left/);
  await expect(timer).toHaveText(/[۰-۹0-9]+:[۰-۹0-9]{2}/);
  const heartbeat = () =>
    page.waitForResponse(
      (r) =>
        r.request().method() === "POST" &&
        new URL(r.url()).pathname.endsWith("/" + id + "/heartbeat") &&
        r.status() === 200,
    );
  const before = (await (await heartbeat()).json()) as { time_remaining_s: number; disconnect_credit_s: number };
  await context.setOffline(true);
  try {
    await page.waitForFunction(() => !navigator.onLine);
    await enterAnswer();
    await expectAnswer();
    const pending = /(?:روی دستگاه|device only) \([1-9۱-۹][0-9۰-۹]*\)/i;
    await expect(status).toHaveText(pending);
    await expect(page.getByRole("status").filter({ hasText: /اینترنت قطع است|You are offline/ })).toBeVisible();
    const frozen = await timer.innerText();
    await page.waitForTimeout(outage * 1000);
    await expectAnswer();
    await expect(status).toHaveText(pending);
    await expect(timer).toHaveText(frozen);
  } catch (error) {
    await context.setOffline(false);
    throw error;
  }
  const [recovered] = await Promise.all([heartbeat(), savedAnswer(page, id), context.setOffline(false)]);
  const after = (await recovered.json()) as { time_remaining_s: number; disconnect_credit_s: number };
  expect(after.disconnect_credit_s - before.disconnect_credit_s).toBeGreaterThanOrEqual(outage - 11);
  expect(before.time_remaining_s - after.time_remaining_s).toBeLessThanOrEqual(13);
  await expect(status).toHaveText(/ذخیره روی سرور|Saved on server/, { timeout: 40_000 });
  await page.reload();
  await expectAnswer();
  await expect(status).toHaveText(/ذخیره روی سرور|Saved on server/);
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
