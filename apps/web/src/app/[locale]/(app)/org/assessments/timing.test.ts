import { beforeEach, expect, it, vi } from "vitest";
import { call } from "@/lib/call";
import { createLink, saveSettings } from "./[id]/actions";
import { inviteCandidates } from "./[id]/invite/actions";
import { createAssessment } from "./new/actions";

const language = vi.hoisted(() => ({ locale: "en" }));
vi.mock("@/lib/call", () => ({ call: vi.fn() }));
vi.mock("@/lib/start", () => ({ startAttempt: vi.fn() }));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));
vi.mock("next-intl/server", () => ({ getLocale: async () => language.locale }));

const api = vi.mocked(call);
const id = "asm_" + "A".repeat(26);
function form(fields: Record<string, string>) {
  const data = new FormData();
  data.set("id", id);
  data.set("_idem", "first");
  for (const [key, value] of Object.entries(fields)) data.set(key, value);
  return data;
}

beforeEach(() => {
  language.locale = "en";
  api.mockReset().mockResolvedValue({ response: new Response(), data: { id, items: [], skipped: [] } });
});

it.each([
  ["deadline_days", "۳۱"],
  ["deadline_days", "1,5"],
  ["deadline_days", " "],
  ["before_deadline_hours", "۱۲٫۵"],
  ["before_deadline_hours", "0"],
  ["after_invite_hours", "2.5"],
  ["after_invite_hours", "-3"],
  ["after_invite_hours", "9000000000"],
  ["before_deadline_hours", "9000000000"],
])("does not substitute the saved schedule when %s is %j", async (key, value) => {
  const data = form({ version: "4", deadline_days: "5", before_deadline_hours: "6", [key]: value });
  expect(await saveSettings(data)).toMatchObject({
    ok: false,
    error: { status: 422, fields: { [key]: expect.stringMatching(/[a-z]/i) } },
  });
  expect(api).not.toHaveBeenCalled();
});

it("allows reminder offsets beyond the default deadline for invitations with their own deadlines", async () => {
  await saveSettings(form({ deadline_days: "۳", before_deadline_hours: "۷۰", after_invite_hours: "۹۰" }));
  expect(api.mock.calls[0]?.[2]?.body).toMatchObject({
    settings: { deadline_days: 3, reminders: { before_deadline_hours: 70, after_invite_hours: 90 } },
  });
});

it("keeps the version and locked settings while changing the deadline and clearing the optional reminder", async () => {
  const data = form({
    version: "4",
    locked: "true",
    deadline_days: "۳۰",
    before_deadline_hours: "١٢",
    after_invite_hours: "",
  });
  expect(await saveSettings(data)).toMatchObject({ ok: true });
  expect(api).toHaveBeenCalledWith("PATCH", "/v1/assessments/" + id, {
    headers: { "If-Match": '"4"' },
    body: { settings: { deadline_days: 30, reminders: { before_deadline_hours: 12, after_invite_hours: null } } },
  });
});

it.each(["۱٬۵", "2.5", "0", "31", "۱۴روز", "1000000000"])("does not send a different deadline for %j", async (days) => {
  language.locale = "fa";
  const result = await inviteCandidates(form({ rows: "Roya", deadline_days: days }));
  expect(result).toMatchObject({
    ok: false,
    error: { status: 422, fields: { deadline_days: expect.stringContaining("روز") } },
  });
  expect(api).not.toHaveBeenCalled();
});

it("uses the entered number of days or leaves the employer default intact", async () => {
  const now = vi.spyOn(Date, "now").mockReturnValue(Date.parse("2026-06-30T22:00:00Z"));
  try {
    await inviteCandidates(form({ rows: "Roya", deadline_days: "۳" }));
    expect(api.mock.calls.at(-1)?.[2]?.body).toMatchObject({ deadline_at: "2026-07-03T22:00:00.000Z" });
    await inviteCandidates(form({ rows: "Roya", deadline_days: "" }));
    expect(api.mock.calls.at(-1)?.[2]?.body).toMatchObject({ deadline_at: null });
  } finally {
    now.mockRestore();
  }
});

it.each(["1O", "۰٫۵", "۰", "۱۰۰٬۰۰۱", "1,00"])("never creates an unlimited or truncated link for %j", async (limit) => {
  expect(await createLink(form({ max_attempts: limit }))).toMatchObject({
    ok: false,
    error: { status: 422, fields: { max_attempts: expect.any(String) } },
  });
  expect(api).not.toHaveBeenCalled();
});

it.each([
  ["۱۰۰٬۰۰۰", 100000],
  ["", null],
] as const)("accepts intentional limit %j without changing the other link fields", async (input, expected) => {
  await createLink(form({ max_attempts: input, require_otp: "on", label: "Hiring" }));
  expect(api).toHaveBeenCalledWith("POST", "/v1/assessments/" + id + "/public-links", {
    headers: { "Idempotency-Key": "first" },
    body: { max_attempts: expected, require_otp: true, label: "Hiring" },
  });
});

it.each(["45.5", "۳۰ دقیقه", "4", "۱۸۱"])("keeps the draft instead of changing the duration %j", async (minutes) => {
  const data = form({ title: "Writing", test_ids: "one", max_minutes: minutes });
  expect(await createAssessment(data)).toMatchObject({
    ok: false,
    error: { status: 422, fields: { max_minutes: expect.any(String) } },
  });
  expect(api).not.toHaveBeenCalled();
});
