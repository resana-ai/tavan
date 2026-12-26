// @vitest-environment node
import { NextRequest } from "next/server";
import { expect, it } from "vitest";
import { ATTEMPT_COOKIE_PREFIX, DEVICE_COOKIE_PREFIX, USER_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";
import { POST } from "./route";

function logout(cookie: string, origin = new URL(env().APP_URL).origin) {
  return POST(
    new NextRequest(origin + "/api/auth/logout?next=https://invalid.test", {
      method: "POST",
      headers: { origin, cookie },
    }),
  );
}

it("clears guest attempts without signing out another Core user on the device", async () => {
  const names = [ATTEMPT_COOKIE_PREFIX + "a", DEVICE_COOKIE_PREFIX + "a"];
  const response = await logout(names.map((name) => name + "=active").join("; "));
  expect(response.status).toBe(303);
  expect(response.headers.get("location")).toBe(new URL(env().APP_URL).href);
  for (const name of names) expect(response.cookies.get(name)?.value).toBe("");
  expect(response.headers.get("Clear-Site-Data")).toContain('"storage"');
});

it("signs out of Core with a fixed client and registered return address", async () => {
  const response = await logout(USER_COOKIE + "=active");
  const destination = new URL(response.headers.get("location")!);
  expect(destination.origin).toBe(new URL(env().OIDC_PUBLIC_ISSUER ?? env().OIDC_ISSUER).origin);
  expect(destination.pathname).toBe("/oauth/logout");
  expect(destination.searchParams.get("client_id")).toBe(env().OIDC_CLIENT_ID);
  expect(destination.searchParams.get("post_logout_redirect_uri")).toBe(env().APP_URL);
  expect(response.cookies.get(USER_COOKIE)?.value).toBe("");
});

it("rejects cross-origin sign out without clearing queued answers", async () => {
  const response = await logout(USER_COOKIE + "=active", "https://invalid.test");
  expect(response.status).toBe(403);
  expect(response.cookies.getAll()).toHaveLength(0);
  expect(response.headers.has("Clear-Site-Data")).toBe(false);
});
