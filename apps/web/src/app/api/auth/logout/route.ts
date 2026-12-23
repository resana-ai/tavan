import { NextResponse } from "next/server";
import { OIDC_COOKIE, ORG_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";
import { discover, publicUrl } from "@/lib/oidc";

export async function POST() {
  const { APP_URL } = env();
  const { end_session_endpoint } = await discover().catch(() => ({ end_session_endpoint: undefined }));
  const target = end_session_endpoint
    ? `${publicUrl(end_session_endpoint)}?post_logout_redirect_uri=${encodeURIComponent(APP_URL)}`
    : APP_URL;
  const response = NextResponse.redirect(target, { status: 303 });
  response.cookies.delete(SESSION_COOKIE);
  response.cookies.delete({ name: OIDC_COOKIE, path: "/api/auth" });
  response.cookies.delete(ORG_COOKIE);
  return response;
}
