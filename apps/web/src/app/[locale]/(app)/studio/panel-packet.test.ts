import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { panelPacket } from "./panel-packet";
import { saveCutScore, signQuestion } from "./actions";

const send = vi.fn<typeof fetch>();
vi.mock("next/headers", () => ({ cookies: async () => new Map() }));
vi.mock("next-intl/server", () => ({ getLocale: async () => "en" }));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));
vi.mock("@/lib/env", () => ({ env: () => ({ API_INTERNAL_URL: "https://tavan.test" }) }));

const expected = { q_demo: 2, q_sample: 1 };
function sheet() {
  return {
    test_id: "test",
    other_metadata: "not for the API",
    draft: {
      expected_version: 4,
      question_versions: { ...expected },
      panel: Array.from({ length: 5 }, (_, i) => ({
        expert_id: "fixture_" + i,
        ratings: { q_demo: i / 4, q_sample: 0.7 },
      })),
    },
  };
}
function entry() {
  const data = new FormData();
  data.set("id", "test");
  data.set("version", "4");
  data.set("versions", JSON.stringify(expected));
  data.set("panel", JSON.stringify(sheet()));
  data.set("locale", "en");
  return data;
}
beforeEach(() => {
  send.mockReset();
  vi.stubGlobal("fetch", send);
});
afterEach(() => vi.unstubAllGlobals());

it.each([
  "{}",
  "not a sheet",
  "[]",
  JSON.stringify(sheet().draft.panel),
  JSON.stringify({ ...sheet(), test_id: "another-test" }),
  JSON.stringify({ ...sheet(), draft: { ...sheet().draft, expected_version: 3 } }),
  JSON.stringify({ ...sheet(), draft: { ...sheet().draft, question_versions: { q_demo: 1, q_sample: 1 } } }),
  JSON.stringify({ ...sheet(), draft: { ...sheet().draft, panel: sheet().draft.panel.slice(0, 4) } }),
])("does not relabel an incomplete or stale worksheet with the displayed versions %#", async (text) => {
  const data = entry();
  data.set("panel", text);
  data.set("confirmed", "on");
  expect((await saveCutScore(data)).ok).toBe(false);
  expect(send).not.toHaveBeenCalled();
});

it("requires distinct reviewers and complete numeric ratings for every question", () => {
  for (const row of [
    { expert_id: " " },
    { expert_id: " FIXTURE_2 " },
    { ratings: { q_demo: null, q_sample: 1 } },
    { ratings: { q_demo: true, q_sample: 1 } },
    { ratings: { q_demo: 0.1, q_sample: -1 } },
    { ratings: { q_demo: 0.1 } },
    { ratings: { q_sample: 0.7, q_other: 0.3 } },
  ]) {
    const stale = sheet();
    Object.assign(stale.draft.panel[0]!, row);
    expect(panelPacket(JSON.stringify(stale), "test", 4, expected)).toBeNull();
  }
});

it("sends only a matched sheet and only after explicit confirmation", async () => {
  const data = entry();
  expect((await saveCutScore(data)).ok).toBe(false);
  expect(send).not.toHaveBeenCalled();
  send.mockResolvedValueOnce(Response.json({ version: 5 }));
  data.set("confirmed", "on");
  expect((await saveCutScore(data)).ok).toBe(true);
  const [url, options] = send.mock.calls[0]!;
  expect(url).toBe("https://tavan.test/v1/ops/tests/test/cut-scores");
  expect(JSON.parse(String(options?.body))).toEqual(sheet().draft);
});

it("posts a correction only for the exact question, pool and revision with no reviewer ID from the form", async () => {
  const data = entry();
  for (const [k, value] of Object.entries({
    item: "q_demo",
    revision: "2",
    pool: "practice",
    decision: "wording",
    confirmed: "on",
    reviewer: "ignored",
  }))
    data.set(k, value);
  send.mockResolvedValueOnce(Response.json({ result: "revise" }));
  expect((await signQuestion(data)).ok).toBe(true);
  expect(JSON.parse(String(send.mock.calls[0]![1]?.body))).toEqual({
    item_id: "q_demo",
    item_version: 2,
    expected_version: 4,
    pool: "practice",
    decision: "wording",
    confirmed: true,
  });
});
