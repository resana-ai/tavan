import path from "node:path";
import { expect, type Page, test } from "@playwright/test";

/**
 * The demo run behind docs/media: the main flow on the local Resana stack, in a real browser.
 *
 *   DEMO_PASSWORD=… DEMO_CANDIDATE_PASSWORD=… pnpm exec playwright test --project=demo
 *
 * An employer (the demo user of Core) builds an assessment from a job ad, publishes it and invites a candidate by
 * email; the candidate follows the mailed link, signs in with Resana, takes it in the player (with a dropped
 * connection in the middle), and the employer reads the result. Core v2, Mailpit and Tavan (web 3700, player 3710,
 * API 8700) must be running; the two accounts exist in Core. Passwords come from the environment, never from here.
 */
const WEB = process.env.DEMO_WEB_URL ?? "http://tavan.localhost:3700";
const MAIL = process.env.DEMO_MAIL_URL ?? "http://localhost:8025";
const MEDIA = path.resolve(__dirname, "../../../docs/media");
const EMPLOYER = {
  email: process.env.DEMO_EMAIL ?? "negar@diginow.example",
  password: process.env.DEMO_PASSWORD ?? "",
};
const CANDIDATE = {
  email: process.env.DEMO_CANDIDATE_EMAIL ?? "ali.rezaei@candidates.example",
  password: process.env.DEMO_CANDIDATE_PASSWORD ?? "",
};

test.skip(
  !EMPLOYER.password || !CANDIDATE.password,
  "DEMO_PASSWORD and DEMO_CANDIDATE_PASSWORD are needed (the local demo accounts)",
);

const shot = (page: Page, name: string, fullPage = false) =>
  page.screenshot({ path: path.join(MEDIA, `${name}.png`), fullPage });

async function coreSignIn(page: Page, who: { email: string; password: string }) {
  await page.waitForURL(/core\.localhost/);
  await page.locator("#email").fill(who.email);
  await page.locator("input[type=password]").fill(who.password);
  await page.locator("button[type=submit]").click();
}

async function confirm(page: Page, open: string, ok: string) {
  await page.getByRole("button", { name: open }).first().click();
  const dialog = page.getByRole("alertdialog").or(page.getByRole("dialog"));
  await dialog.waitFor();
  await dialog.getByRole("button", { name: ok }).click();
}

/** The free plan allows one active assessment: archive what an earlier run left. */
async function archiveActive(page: Page) {
  await page.goto(`${WEB}/org/assessments`);
  await page.waitForLoadState("networkidle");
  const hrefs = await page
    .locator("tbody tr")
    .filter({ hasText: "فعال" })
    .locator("a")
    .evaluateAll((a) => [...new Set(a.map((x) => (x as HTMLAnchorElement).getAttribute("href")))]);
  for (const href of hrefs.filter((h): h is string => Boolean(h))) {
    await page.goto(`${WEB}${href}`);
    await confirm(page, "بایگانی", "بایگانی");
    await page.waitForTimeout(1500);
  }
}

async function inviteLink(request: import("@playwright/test").APIRequestContext, email: string): Promise<string> {
  for (let i = 0; i < 40; i++) {
    const found = await (await request.get(`${MAIL}/api/v1/search`, { params: { query: `to:${email}` } })).json();
    const message = (found.messages ?? []).find((m: { Subject: string }) => m.Subject.includes("آزمون"));
    if (message) {
      const body = await (await request.get(`${MAIL}/api/v1/message/${message.ID}`)).json();
      const link = /http:\/\/[^\s]+\/t\/[A-Za-z0-9_-]+/.exec(body.Text as string);
      if (link) return link[0];
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error("the invitation mail did not arrive");
}

test("the main flow on the stack: build, publish, invite, take (offline in the middle), read the result", async ({
  browser,
  request,
}) => {
  test.setTimeout(360_000);
  const title = `برنامه‌نویس پایتون، مصاحبه‌ی فنی (${Date.now() % 10000})`;

  // 1. the employer signs in with Resana
  const employerCtx = await browser.newContext({ locale: "fa-IR", viewport: { width: 1280, height: 900 } });
  const employer = await employerCtx.newPage();
  await employer.goto(`${WEB}/api/auth/login?returnTo=/dashboard`);
  await shot(employer, "01-resana-sign-in");
  await coreSignIn(employer, EMPLOYER);
  await employer.waitForURL(/\/dashboard/);
  await employer.waitForLoadState("networkidle");
  await shot(employer, "02-dashboard");

  // 2. an assessment from a job ad
  await archiveActive(employer);
  await employer.goto(`${WEB}/org/assessments/new`);
  await employer.waitForLoadState("networkidle");
  await employer
    .locator("textarea[name=job_text]")
    .fill("به دنبال برنامه‌نویس پایتون با تسلط به SQL و کار با Git برای تیم محصول هستیم.");
  await employer.getByRole("button", { name: "پیشنهاد بده" }).click();
  await expect(employer.locator("input[name=test_ids]:checked").first()).toBeAttached({ timeout: 15_000 });
  await employer.locator("input[name=max_minutes]").fill("120");
  await employer.locator("input[name=title]").fill(title);
  await shot(employer, "03-builder-from-job-ad");
  await employer.getByRole("button", { name: "ساخت آزمون" }).click();
  await employer.waitForURL(/\/org\/assessments\/asm_/);
  await employer.waitForLoadState("networkidle");
  await shot(employer, "04-assessment-draft", true);

  // 3. publish (parts and question versions lock), invite by email
  const assessmentUrl = employer.url();
  await employer.getByRole("button", { name: "انتشار" }).first().click();
  await shot(employer, "05-publish-confirm");
  await employer
    .getByRole("alertdialog")
    .or(employer.getByRole("dialog"))
    .getByRole("button", { name: "انتشار" })
    .click();
  await employer.waitForTimeout(2000);
  await employer.goto(`${assessmentUrl}/invite`);
  await employer.waitForLoadState("networkidle");
  const form = employer.locator("form").first();
  await form.locator("select[name=channel]").selectOption("email");
  await form.locator("textarea[name=rows]").fill(`علی رضایی, ${CANDIDATE.email}, ATS-2041`);
  await form.locator("textarea[name=message]").fill("سلام علی عزیز، این آزمون فنی مرحله‌ی اول مصاحبه است. موفق باشید.");
  await form.getByRole("button", { name: "ارسال دعوت‌ها" }).click();
  await expect(employer.getByText(/دعوت فرستاده شد/)).toBeVisible({ timeout: 15_000 });
  await shot(employer, "06-invitations-sent");

  // 4. the candidate follows the mailed link, signs in with Resana, takes the assessment in the player
  const link = await inviteLink(request, CANDIDATE.email);
  const candidateCtx = await browser.newContext({ locale: "fa-IR", viewport: { width: 1280, height: 900 } });
  const candidate = await candidateCtx.newPage();
  await candidate.goto(link);
  await candidate.waitForLoadState("networkidle");
  await shot(candidate, "07-candidate-landing");
  await candidate.getByRole("link", { name: "ورود با رسانا" }).click();
  await coreSignIn(candidate, CANDIDATE);
  await candidate.waitForURL(/\/t\//);
  await candidate.getByLabel(/نتیجه‌ام فقط به/).click();
  await shot(candidate, "08-consent");
  await candidate.getByRole("button", { name: "ادامه: بررسی دستگاه" }).click();
  await candidate.waitForURL(/check/);
  await candidate.waitForTimeout(3500);
  await shot(candidate, "09-system-check");
  await candidate.getByRole("link", { name: "ادامه به قوانین" }).click();
  await candidate.getByLabel("قوانین را خواندم و قبول دارم").click();
  await shot(candidate, "10-rules");
  await candidate.getByRole("button", { name: "شروع آزمون" }).click();
  await candidate.waitForURL(/\/q\/0/);

  for (let n = 0; n < 40; n++) {
    await candidate.waitForTimeout(600);
    const radios = candidate.getByRole("radio");
    const boxes = candidate.getByRole("checkbox");
    if (await radios.count()) await radios.nth(n % 2).check();
    else if (await boxes.count()) await boxes.first().check();
    if (n === 0) await shot(candidate, "11-question");
    if (n === 1) {
      // the connection drops while answering: the answer is queued on the device, the clock keeps its credit
      await candidateCtx.setOffline(true);
      await candidate.waitForTimeout(1500);
      if (await radios.count()) await radios.nth(0).check();
      await expect(
        candidate
          .getByRole("status")
          .filter({ hasText: /ذخیره|صف|آفلاین|اتصال/ })
          .first(),
      ).toBeVisible();
      await shot(candidate, "12-offline-banner");
      await candidateCtx.setOffline(false);
      await candidate.waitForTimeout(4500);
    }
    const next = candidate.getByRole("button", { name: "بعدی" });
    const nextSection = candidate.getByRole("button", { name: "بخش بعدی" });
    const review = candidate.getByRole("link", { name: "مرور و ارسال" });
    if (await next.count()) await next.click();
    else if (await nextSection.count()) await nextSection.click();
    else if (await review.count()) {
      await review.click();
      break;
    } else break;
  }
  await candidate.waitForURL(/review/);
  await shot(candidate, "13-review");
  await candidate.getByRole("button", { name: "ارسال نهایی" }).click();
  await candidate.getByRole("button", { name: "ارسال نهایی" }).last().click();
  await candidate.waitForURL(/done/, { timeout: 30_000 });
  await shot(candidate, "14-submitted");

  // 5. the employer reads the result: score with its uncertainty, section bars, integrity status (never a verdict)
  await employer.goto(`${assessmentUrl}/results`);
  await expect(employer.getByText("ATS-2041").or(employer.getByText("علی رضایی")).first()).toBeVisible({
    timeout: 60_000,
  });
  await shot(employer, "15-results", true);
  await employer.getByRole("link", { name: "علی رضایی" }).first().click();
  await employer.waitForLoadState("networkidle");
  await shot(employer, "16-candidate-report", true);

  // 6. the candidate's own history on tavan-web, with the employer-sent test in it
  const own = await candidateCtx.newPage();
  await own.goto(`${WEB}/api/auth/login?returnTo=/me/attempts`);
  await own.waitForURL(/\/me\/attempts/);
  await own.waitForLoadState("networkidle");
  await shot(own, "17-candidate-history");
  await employerCtx.close();
  await candidateCtx.close();
});
