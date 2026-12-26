import { NextRequest } from "next/server";
import { afterEach, expect, it, vi } from "vitest";
import { GET, POST, PUT } from "@/app/api/tv/[...path]/route";
import { flag, int, latin, list, rials, text } from "./form";
import { api, hasUser } from "./server";
import {
  loadChallenge,
  requestAccommodation,
  requestExtension,
  resumeWithCode,
  sendPublicOtp,
  startFromInvitation,
  startFromPublicLink,
  withdrawInvitation,
} from "./start-actions";

const jar = vi.hoisted(() => ({ set: vi.fn(), has: vi.fn(), get: vi.fn() }));
vi.mock("next/headers", () => ({ cookies: async () => jar }));
vi.mock("server-only", () => ({}));
vi.mock("next-intl/server", () => ({ getLocale: async () => "fa" }));
vi.mock("./env", () => ({
  env: () => ({ APP_URL: "https://player.example.test", API_INTERNAL_URL: "http://127.0.0.1:1" }),
}));
afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

function setup(...responses: Response[]) {
  const requests = vi.fn<typeof fetch>();
  for (const response of responses) requests.mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", requests);
  return requests;
}
const invite = "privateInvitationForPlayer";
const attempt = "att_local";
const answer = () =>
  Response.json({
    attempt: { id: attempt },
    token:
      "synthetic." +
      Buffer.from(JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 3600 })).toString("base64url") +
      ".local",
  });
const publicInput = {
  locale: "en",
  name: "  Dana  ",
  phone: "۰۹۱۲ ۰۰۰ ۰۰۰۰",
  otpId: "one",
  code: "۱۲٣ ۴۵۶",
  shareResult: true,
};

it("keeps the consent step separate from starting an invitation and stores the attempt only on success", async () => {
  const ok = Response.json({ agreed: true });
  const http = setup(Response.json({ title: "Not available", code: "closed" }, { status: 410 }), ok, answer());
  await expect(startFromInvitation(invite, "en", true, false)).resolves.toMatchObject({
    ok: false,
    status: 410,
    code: "closed",
  });
  expect(jar.set).not.toHaveBeenCalled();
  await expect(startFromInvitation(invite, "fa", true, true)).resolves.toEqual({ ok: true, attemptId: attempt });
  expect(http.mock.calls.map(([url]) => String(url).split("/").pop())).toEqual(["consent", "consent", "attempts"]);
  const start = http.mock.calls.at(-1)?.[1];
  expect(JSON.parse(String(start?.body))).toEqual({ locale: "fa", low_bandwidth: true });
  expect(jar.set).toHaveBeenCalledTimes(2);
  expect(jar.set.mock.calls.map(([key]) => key)).toEqual(["tavan_at_att_local", "tavan_dv_att_local"]);
  expect(jar.set.mock.calls[1]?.[2]).toMatchObject({ secure: true, httpOnly: true, sameSite: "lax", path: "/" });
  expect(start?.headers).toMatchObject({ "X-Tavan-Device": jar.set.mock.calls[1]?.[1], "Accept-Language": "fa" });
});
it("ends the start flow after an expired assessment and leaves the original attempt alone", async () => {
  setup(Response.json({ agreed: true }), Response.json({ code: "expired" }, { status: 410 }));
  await expect(startFromInvitation(invite, "en", true, false)).resolves.toMatchObject({ ok: false, status: 410 });
  expect(jar.set).not.toHaveBeenCalled();
});

it("recognizes an additional required check and preserves a user-supplied answer", async () => {
  const http = setup(
    Response.json({ id: "one" }, { status: 201 }),
    Response.json({ captcha_required: true }, { status: 429 }),
    Response.json({ question: "Displayed prompt", token: "visible-challenge" }),
    answer(),
  );
  expect(await sendPublicOtp(invite, publicInput.phone)).toMatchObject({ ok: true, otpId: "one" });
  expect(await startFromPublicLink(invite, publicInput)).toMatchObject({
    ok: false,
    status: 429,
    captchaRequired: true,
  });
  expect(jar.set).not.toHaveBeenCalled();
  const challenge = await loadChallenge(invite);
  expect(challenge?.question).toEqual("Displayed prompt");
  expect(
    await startFromPublicLink(invite, { ...publicInput, captchaToken: challenge?.token, captchaAnswer: "۴" }),
  ).toEqual({ ok: true, attemptId: attempt });
  expect(JSON.parse(String(http.mock.calls[3]?.[1]?.body))).toMatchObject({
    name: "Dana",
    phone: "09120000000",
    code: "123456",
    captcha_token: "visible-challenge",
    captcha_answer: "4",
  });
});

it("reports missing codes and closed invitation links without creating a session", async () => {
  const calls = setup(Response.json({ title: "Closed" }, { status: 410 }), Response.json({}, { status: 410 }));
  expect(await sendPublicOtp(invite, "09120000000")).toMatchObject({ ok: false, title: "Closed" });
  expect(await loadChallenge(invite)).toBeNull();
  await expect(startFromInvitation("", "en", true, false)).resolves.toMatchObject({ ok: false, status: 404 });
  await expect(startFromPublicLink("", publicInput)).resolves.toMatchObject({ ok: false, status: 404 });
  expect(await sendPublicOtp("", "")).toMatchObject({ ok: false });
  expect(await loadChallenge("")).toBeNull();
  expect(calls).toHaveBeenCalledTimes(2);
  expect(jar.set).not.toHaveBeenCalled();
});
it("normalizes pasted Persian resume digits without changing the attempt ID", async () => {
  const http = setup(Response.json({ code: "expired" }, { status: 410 }), answer());
  await expect(resumeWithCode(attempt, "۱۲۳۴۵۶")).resolves.toMatchObject({ ok: false, status: 410 });
  expect(jar.set).not.toHaveBeenCalled();
  await expect(resumeWithCode(" att_local ", "۱۲۳ ۴۵۶")).resolves.toEqual({ ok: true, attemptId: attempt });
  expect(JSON.parse(String(http.mock.calls[1]?.[1]?.body))).toEqual({ attempt_id: attempt, code: "123456" });
});

it("uses the correct actor and locale for adjustments, postponement and withdrawal", async () => {
  jar.get.mockImplementation((name: string) => ({ value: "local-" + name }));
  jar.has.mockReturnValue(true);
  const http = setup(
    new Response(null, { status: 204 }),
    Response.json({}),
    Response.json({}),
    new Response("offline", { status: 503 }),
  );
  expect(await hasUser()).toBe(true);
  expect(await requestAccommodation(attempt, "breaks")).toBe(true);
  expect(http.mock.calls[0]?.[1]?.headers).toMatchObject({
    "X-Tavan-Device": "local-tavan_dv_att_local",
    Authorization: "Bearer local-tavan_at_att_local",
  });
  expect(await requestExtension(invite, "Shift changed")).toBe(true);
  expect(JSON.parse(String(http.mock.calls[1]?.[1]?.body))).toEqual({ reason: "Shift changed", days: 3 });
  expect(await withdrawInvitation(invite)).toBe(true);
  expect(http.mock.calls[2]?.[1]?.headers).toMatchObject({ Authorization: "Bearer local-tavan_player_session" });
  expect(await api("GET", "/v1/me")).toMatchObject({ ok: false, status: 503 });
  http.mockRejectedValueOnce(new Error("offline"));
  expect(await api("GET", "/v1/me")).toEqual({ ok: false, status: 0 });
});

it("uses locale form conventions for clearable fields, mixed digits, lists, integer and currency entry", () => {
  const f = new FormData();
  f.set("title", "   title  ");
  f.set("blank", "   ");
  f.set("check", "on");
  f.set("save", "true");
  f.set("amount", "۱۲٬۳۴۵");
  f.set("fraction", "۱.۴");
  f.append("items", "a");
  f.append("items", "");
  f.append("items", "b");
  expect([text(f, "title"), text(f, "blank"), text(f, "missing")]).toEqual(["title", undefined, undefined]);
  expect([flag(f, "check"), flag(f, "save"), flag(f, "blank")]).toEqual([true, true, false]);
  expect(latin("۰1,۲ ٣")).toBe("0123");
  expect(int(f, "fraction")).toBe(1);
  expect(int(f, "title")).toBeUndefined();
  expect(int(f, "blank")).toBeUndefined();
  expect(rials(f, "amount")).toBe(123450);
  expect(rials(f, "blank")).toBeUndefined();
  expect(list(f, "items")).toEqual(["a", "b"]);
});

function browser(path: string, method = "GET", cookie?: string) {
  return [
    new NextRequest("http://localhost/api/tv/" + path, {
      method,
      headers: {
        ...(cookie ? { cookie } : {}),
        "accept-language": "fa",
        "x-tavan-device": "left",
        "if-match": "4",
      },
      ...(method === "GET" ? {} : { body: "{}" }),
    }),
    { params: Promise.resolve({ path: path.split("/") }) },
  ] as const;
}
it("relays a saved answer with its revision and surfaces the retry interval", async () => {
  const http = setup(Response.json({ title: "retry" }, { status: 429, headers: { "retry-after": "12" } }));
  const response = await PUT(
    ...browser("v1/attempts/att_local/responses/itm_one", "PUT", "tavan_at_att_local=local; tavan_dv_att_local=right"),
  );
  expect(response.status).toBe(429);
  expect(response.headers.get("retry-after")).toBe("12");
  expect(response.headers.get("cache-control")).toBe("no-store");
  const headers = new Headers(http.mock.calls[0]?.[1]?.headers);
  expect(headers.get("if-match")).toBe("4");
  expect(headers.get("x-tavan-device")).toBe("right");
  expect(headers.get("authorization")).toBe("Bearer local");
});
it("returns 401 for a stale attempt and routes an anonymous restart without its previous cookie", async () => {
  const http = setup(new Response(null, { status: 204 }));
  expect((await GET(...browser("v1/attempts/att_local/result"))).status).toBe(401);
  expect(http).not.toHaveBeenCalled();
  expect((await POST(...browser("v1/attempts/resume", "POST"))).status).toBe(204);
  expect(new Headers(http.mock.calls[0]?.[1]?.headers).get("x-tavan-device")).toBe("left");
});
