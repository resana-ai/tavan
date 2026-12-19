import type { NextRequest } from "next/server";
import { ATTEMPT_COOKIE_PREFIX, DEVICE_COOKIE_PREFIX } from "@/lib/constants";
import { env } from "@/lib/env";

/**
 * The player's door to tavan-api. Only the calls of the exam flow pass, each with the token of the attempt it
 * names (from its own cookie); starting an attempt is a server action, not a proxied call. Nothing else of the
 * API is reachable from the browser, and the attempt token is never readable by page scripts.
 */
const ALLOWED: { method: string; pattern: RegExp; auth: "attempt" | "none" }[] = [
  {
    method: "GET",
    pattern:
      /^v1\/attempts\/(att_[A-Za-z0-9]+)(\/(sections\/\d+|result|runs\/[A-Za-z0-9_]+|stream|feedback\/[A-Za-z0-9_]+))?$/,
    auth: "attempt",
  },
  { method: "PUT", pattern: /^v1\/attempts\/(att_[A-Za-z0-9]+)\/(responses|marks)\/[A-Za-z0-9_]+$/, auth: "attempt" },
  { method: "DELETE", pattern: /^v1\/attempts\/(att_[A-Za-z0-9]+)\/marks\/[A-Za-z0-9_]+$/, auth: "attempt" },
  {
    method: "POST",
    pattern:
      /^v1\/attempts\/(att_[A-Za-z0-9]+)\/(heartbeat|events|submit|runs|resume-codes|item-reports|accommodations|sections\/\d+\/close)$/,
    auth: "attempt",
  },
  { method: "POST", pattern: /^v1\/attempts\/resume$/, auth: "none" },
  { method: "GET", pattern: /^v1\/(invitations|public-links)\/[A-Za-z0-9]+\/(landing|captcha)$/, auth: "none" },
  { method: "POST", pattern: /^v1\/public-links\/[A-Za-z0-9]+\/otp$/, auth: "none" },
];
const FORWARD = ["content-type", "if-match", "idempotency-key", "accept", "accept-language"];

async function handle(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const path = (await params).path.join("/");
  const rule = ALLOWED.find((r) => r.method === request.method && r.pattern.test(path));
  if (!rule) return Response.json({ type: "about:blank", title: "Not found", status: 404 }, { status: 404 });
  const headers = new Headers();
  for (const name of FORWARD) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  if (rule.auth === "attempt") {
    const id = /att_[A-Za-z0-9]+/.exec(path)?.[0] ?? "";
    const token = request.cookies.get(`${ATTEMPT_COOKIE_PREFIX}${id}`)?.value;
    if (!token)
      return Response.json(
        { type: "about:blank", title: "Unauthorized", status: 401, code: "unauthenticated" },
        { status: 401 },
      );
    headers.set("authorization", `Bearer ${token}`);
    const device = request.cookies.get(`${DEVICE_COOKIE_PREFIX}${id}`)?.value;
    if (device) headers.set("x-tavan-device", device);
  } else {
    const device = request.headers.get("x-tavan-device");
    if (device) headers.set("x-tavan-device", device);
  }
  const upstream = await fetch(`${env().API_INTERNAL_URL}/${path}${request.nextUrl.search}`, {
    method: request.method,
    headers,
    body: ["GET", "HEAD", "DELETE"].includes(request.method) ? undefined : await request.arrayBuffer(),
    cache: "no-store",
    signal: request.signal,
  });
  const out = new Headers();
  for (const name of ["content-type", "etag", "retry-after", "cache-control"]) {
    const value = upstream.headers.get(name);
    if (value) out.set(name, value);
  }
  out.set("cache-control", "no-store");
  return new Response(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers: out });
}

export { handle as GET, handle as POST, handle as PUT, handle as DELETE };
