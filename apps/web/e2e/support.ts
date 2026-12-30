import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

/** Sign in through the dev identity provider (a stand-in for Core): pick a persona of the API\'s Core stand-in. */
export async function signIn(page: Page, persona: string, returnTo = "/dashboard") {
  await page.goto(`/api/auth/login?returnTo=${encodeURIComponent(returnTo)}`);
  await page.locator(`a[href*="persona=${persona}"]`).click();
  await page.waitForURL(new RegExp(returnTo.replace(/[?]/g, "\\?")));
}

/** WCAG 2.2 AA through axe: no violation of the tags below on the current page. */
export async function expectAccessible(page: Page) {
  // Read the rendered text once the page entrance has settled. Sampling a
  // partly transparent card can report inconsistent foreground contrast.
  await page.evaluate(async () => {
    await document.fonts.ready;
    // Allow a streamed panel to join the layout before querying animations.
    await new Promise<void>((settled) => requestAnimationFrame(() => requestAnimationFrame(() => settled())));
    const entrances = document
      .getAnimations()
      .filter(
        (animation) =>
          animation instanceof CSSAnimation &&
          animation.animationName === "rise-in" &&
          animation.playState === "running",
      );
    await Promise.allSettled(entrances.map((animation) => animation.finished));
  });
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}
