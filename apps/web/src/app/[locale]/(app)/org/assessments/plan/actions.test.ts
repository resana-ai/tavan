import { beforeEach, expect, it, vi } from "vitest";
import { call } from "@/lib/call";
import { getMe } from "@/lib/session";
import type { Me } from "@/lib/types";
import { saveDraft } from "./actions";

vi.mock("@/lib/call", () => ({ call: vi.fn() }));
vi.mock("@/lib/session", () => ({ getMe: vi.fn() }));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));

function draft() {
  const form = new FormData();
  for (const [key, value] of Object.entries({
    _idem: "stable",
    org_id: "org_A",
    locale: "en",
    title: "Tech support",
    test_ids: "tst_a",
    versions: "2",
    minutes: "60",
    publish: "on",
    job_text: "private",
  }))
    form.set(key, value);
  return form;
}
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getMe).mockResolvedValue({ org_id: "org_A", can: { recruiter: true } } as Me);
});
it("enforces a reviewed draft and strips unrelated fields", async () => {
  vi.mocked(call).mockResolvedValue({ response: new Response("{}", { status: 201 }), data: { id: "draft_1" } });
  expect(await saveDraft(draft())).toEqual({ ok: true, data: { id: "draft_1" } });
  expect(call).toHaveBeenCalledWith("POST", "/v1/assessments", {
    headers: { "Idempotency-Key": "stable" },
    body: {
      title: "Tech support",
      test_ids: ["tst_a"],
      reviewed_versions: { tst_a: 2 },
      max_minutes: 60,
      publish: false,
    },
  });
});
it("refuses a stale workspace, duplicate ids and invalid limits", async () => {
  for (const [key, value] of [
    ["org_id", "org_B"],
    ["minutes", "182"],
    ["minutes", "7.5"],
    ["versions", "0"],
    ["title", "x"],
  ] as const) {
    const data = draft();
    data.set(key, value);
    expect((await saveDraft(data)).ok).toBe(false);
  }
  const data = draft();
  data.append("test_ids", "tst_a");
  data.append("versions", "2");
  expect((await saveDraft(data)).ok).toBe(false);
  expect(call).not.toHaveBeenCalled();
});
