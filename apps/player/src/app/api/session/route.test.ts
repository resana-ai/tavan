// @vitest-environment node
import { NextRequest } from "next/server";
import { expect, it } from "vitest";
import { ATTEMPT_COOKIE_PREFIX, DEVICE_COOKIE_PREFIX, OIDC_COOKIE, USER_COOKIE } from "@/lib/constants";
import { POST } from "./route";
import { POST as logout } from "../auth/logout/route";

const attempt = "att_a123";
const device = "device-123";
const valid = { sub: attempt, aud: "tavan-attempt", exp: Math.floor(Date.now() / 1000) + 900 };
const encode = (payload: unknown) => `header.${Buffer.from(JSON.stringify(payload)).toString("base64url")}.signature`;
const handoff = (data: unknown) =>
  POST(new NextRequest("http://site.test/api/session", { method: "POST", body: JSON.stringify(data) }));

it("rejects broken, expired and cross-attempt handoffs without writing cookies", async () => {
  for (const token of [
    0,
    [],
    "a.a.a",
    encode(null),
    encode({ ...valid, aud: "other" }),
    encode({ ...valid, sub: "att_b" }),
    encode({ ...valid, exp: 1 }),
    encode({ ...valid, exp: "later" }),
  ]) {
    const reply = await handoff({ attempt, device, token });
    expect(reply.status).toBe(400);
    expect(reply.cookies.getAll()).toHaveLength(0);
  }
  expect((await handoff(null)).status).toBe(400);
});

it("scopes cookies to the attempt and signs out all devices in this browser, leaving sibling products alone", async () => {
  const reply = await handoff({ attempt, device, token: encode(valid) });
  expect(reply.status).toBe(200);
  expect(reply.cookies.get(ATTEMPT_COOKIE_PREFIX + attempt)).toMatchObject({
    httpOnly: true,
    sameSite: "lax",
    path: "/",
  });
  const names = [
    ATTEMPT_COOKIE_PREFIX + attempt,
    ATTEMPT_COOKIE_PREFIX + "att_b",
    DEVICE_COOKIE_PREFIX + attempt,
    USER_COOKIE,
    OIDC_COOKIE,
  ];
  const cookie = [...names, "sibling"].map((name) => name + "=active").join("; ");
  const response = await logout(
    new NextRequest("http://site.test/api/auth/logout", { method: "POST", headers: { cookie } }),
  );
  expect(response.status).toBe(303);
  expect(response.headers.get("Clear-Site-Data")).toContain('"storage"');
  for (const name of names)
    expect(response.cookies.get(name)).toMatchObject({ value: "", path: name === OIDC_COOKIE ? "/api/auth" : "/" });
  expect(response.cookies.has("sibling")).toBe(false);
});
