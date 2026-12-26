import { expect, test } from "@playwright/test";

test("the player's pages do not load anything from another origin", async ({ page }) => {
  const foreign: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (
      !["localhost", "127.0.0.1", "tavan.localhost"].includes(url.hostname) &&
      !url.protocol.startsWith("data") &&
      !url.protocol.startsWith("blob")
    )
      foreign.push(request.url());
  });
  await page.goto("/");
  await page.goto("/resume");
  expect(foreign).toEqual([]);
});
