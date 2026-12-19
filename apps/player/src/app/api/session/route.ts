import { type NextRequest, NextResponse } from "next/server";
import { ATTEMPT_COOKIE_PREFIX, DEVICE_COOKIE_PREFIX } from "@/lib/constants";
import { env } from "@/lib/env";

/**
 * The launch page hands over the attempt token it received in the URL fragment; it becomes an httpOnly
 * cookie scoped to this one attempt, so scripts on the page never hold it and it opens nothing else.
 */
export async function POST(request: NextRequest) {
  const invalid = () => NextResponse.json({ error: "invalid" }, { status: 400 });
  const body: unknown = await request.json().catch(() => null);
  if (!body || typeof body !== "object") return invalid();
  const { attempt, token, device } = body as Record<string, unknown>;
  if (typeof attempt !== "string" || !/^att_[A-Za-z0-9]{1,64}$/.test(attempt)) return invalid();
  if (typeof device !== "string" || !/^[A-Za-z0-9-]{4,64}$/.test(device)) return invalid();
  if (
    typeof token !== "string" ||
    token.length > 3500 ||
    !/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(token)
  )
    return invalid();
  // These claims only constrain cookie scope and lifetime. The API verifies the signature and device.
  let maxAge: number;
  try {
    const claims = JSON.parse(Buffer.from(token.split(".")[1]!, "base64url").toString("utf8"));
    if (claims?.aud !== "tavan-attempt" || claims.sub !== attempt || !Number.isSafeInteger(claims.exp))
      return invalid();
    maxAge = Math.min(claims.exp - Math.floor(Date.now() / 1000), 9 * 86400);
    if (maxAge <= 0) return invalid();
  } catch {
    return invalid();
  }
  const response = NextResponse.json({ ok: true });
  response.cookies.set(`${ATTEMPT_COOKIE_PREFIX}${attempt}`, token, {
    httpOnly: true,
    secure: env().APP_URL.startsWith("https://"),
    sameSite: "lax",
    path: "/",
    maxAge,
  });
  response.cookies.set(`${DEVICE_COOKIE_PREFIX}${attempt}`, device, {
    httpOnly: true,
    secure: env().APP_URL.startsWith("https://"),
    sameSite: "lax",
    path: "/",
    maxAge,
  });
  return response;
}
