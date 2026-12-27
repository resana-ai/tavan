import { beforeEach, describe, expect, it, vi } from "vitest";
import { call } from "@/lib/call";
import { invitationAction, saveSettings } from "./actions";
import { findTests, saveParts } from "./part-actions";

vi.mock("@/lib/call", () => ({ call: vi.fn() }));
vi.mock("@/lib/start", () => ({ startAttempt: vi.fn() }));
vi.mock("next-intl/server", () => ({ getLocale: async () => "en" }));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));

const id = "asm_" + "A".repeat(26);
const testId = "tst_" + "B".repeat(26);
const test = {
  id: testId,
  title_fa: "نوشتن",
  title_en: "Writing",
  skill_id: "writing",
  code_off: false,
  duration_min: 30,
  question_count: 8,
  has_coding: false,
  version: 2,
};
const old = { id: "c1", title: "Reading", kind: "items", item_ids: ["q1"], weight: 3, minutes: 20 };
const draft = { version: 6, status: "draft", components: [old] };
const part = "add:" + testId + ":2";
const api = vi.mocked(call);
const ok = (data: unknown) => ({ data, response: new Response() });

beforeEach(() => {
  api.mockReset();
});

describe("assessment parts", () => {
  it("passes the search and continuation to the public catalogue without personal credentials", async () => {
    api.mockResolvedValueOnce(ok({ items: [test], next_cursor: "next-page" }));
    const result = await findTests(" writing ", "cursor");
    expect(api).toHaveBeenCalledWith("GET", "/v1/tests", {
      anonymous: true,
      query: { q: "writing", cursor: "cursor", limit: 8, sort: "title" },
    });
    expect(result?.next).toBe("next-page");
    expect(result?.items[0]).toMatchObject({ key: part, title: "Writing", minutes: 30, questions: 8 });
  });

  it("retains existing item IDs and weights, resolving new test metadata on the server", async () => {
    api.mockResolvedValueOnce(ok(draft)).mockResolvedValueOnce(ok(test)).mockResolvedValueOnce(ok({}));
    expect(await saveParts(id, 6, [part, "keep:c1"])).toBe(200);
    expect(api).toHaveBeenLastCalledWith("PATCH", "/v1/assessments/" + id, {
      headers: { "If-Match": '"6"' },
      body: {
        components: [
          expect.objectContaining({ id: "c2", test_id: testId, test_version: 2, skill_id: "writing", minutes: 30 }),
          old,
        ],
      },
    });
  });

  it("rejects malformed IDs, repeated keys, empty drafts and excess rows before a call", async () => {
    for (const keys of [[], [part, part], Array.from({ length: 11 }, (_, i) => "keep:" + i)]) {
      expect(await saveParts(id, 6, keys)).toBe(422);
    }
    expect(await saveParts("not/a/draft", 6, [part])).toBe(422);
    expect(api).not.toHaveBeenCalled();
    api.mockResolvedValueOnce(ok(draft));
    expect(await saveParts(id, 6, ["add:other/test:1"])).toBe(422);
    expect(api).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["active", 6],
    ["draft", 7],
    ["archived", 6],
  ] as const)("cannot modify %s version %s when editing snapshot 6", async (status, version) => {
    api.mockResolvedValueOnce(ok({ ...draft, status, version }));
    expect(await saveParts(id, 6, [part])).toBe(412);
    expect(api).toHaveBeenCalledTimes(1);
  });

  it("refuses changed catalogue content, disabled coding and excessive total duration", async () => {
    for (const [change, status] of [
      [{ version: 3 }, 412],
      [{ code_off: true }, 422],
      [{ duration_min: 170 }, 422],
    ] as const) {
      api.mockResolvedValueOnce(ok(draft)).mockResolvedValueOnce(ok({ ...test, ...change }));
      expect(await saveParts(id, 6, ["keep:c1", part])).toBe(status);
    }
    expect(api.mock.calls.every(([method]) => method === "GET")).toBe(true);
  });

  it("returns the server conflict if a concurrent change landed after the read", async () => {
    api
      .mockResolvedValueOnce(ok(draft))
      .mockResolvedValueOnce(ok(test))
      .mockResolvedValueOnce({ response: new Response(null, { status: 412 }) });
    expect(await saveParts(id, 6, [part])).toBe(412);
    expect(api).toHaveBeenCalledTimes(3);
  });
});

it("sends only the editable fields of a published assessment", async () => {
  api.mockResolvedValueOnce(ok({}));
  const form = new FormData();
  form.set("id", id);
  form.set("version", "7");
  form.set("deadline_days", "۹");
  form.set("locked", "true");
  await saveSettings(form);
  expect(api).toHaveBeenCalledWith("PATCH", "/v1/assessments/" + id, {
    headers: { "If-Match": '"7"' },
    body: { settings: { deadline_days: 9, reminders: { before_deadline_hours: 24, after_invite_hours: null } } },
  });
});

it("does not forward arbitrary invitation actions", async () => {
  const form = new FormData();
  form.set("id", "inv_1");
  form.set("action", "unknown");
  expect((await invitationAction(form)).ok).toBe(false);
  expect(api).not.toHaveBeenCalled();
});
