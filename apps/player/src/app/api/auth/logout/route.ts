import { type NextRequest, NextResponse } from "next/server";
import { ATTEMPT_COOKIE_PREFIX, DEVICE_COOKIE_PREFIX, OIDC_COOKIE, USER_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";

export async function POST(request: NextRequest) {
  const { APP_URL, OIDC_PUBLIC_ISSUER, OIDC_ISSUER, OIDC_CLIENT_ID } = env();
  const origin = request.headers.get("origin");
  if (origin && origin !== new URL(APP_URL).origin) {
    return NextResponse.json({ error: "forbidden" }, { status: 403 });
  }
  // A guest attempt has no Core session of its own to close.
  let target = new URL(APP_URL);
  if (request.cookies.get(USER_COOKIE)?.value) {
    target = new URL("/oauth/logout", OIDC_PUBLIC_ISSUER ?? OIDC_ISSUER);
    target.searchParams.set("client_id", OIDC_CLIENT_ID);
    target.searchParams.set("post_logout_redirect_uri", APP_URL);
  }
  const response = NextResponse.redirect(target, { status: 303 });
  // Clear offline answers and scratch notes on this origin only.
  response.headers.set("Clear-Site-Data", '"cache", "storage"');
  response.headers.set("Cache-Control", "no-store");
  response.cookies.delete(USER_COOKIE);
  response.cookies.delete({ name: OIDC_COOKIE, path: "/api/auth" });
  // An attempt authorizes API requests independently of the signed-in user.
  for (const { name } of request.cookies.getAll()) {
    if (name.startsWith(ATTEMPT_COOKIE_PREFIX) || name.startsWith(DEVICE_COOKIE_PREFIX)) response.cookies.delete(name);
  }
  return response;
}
