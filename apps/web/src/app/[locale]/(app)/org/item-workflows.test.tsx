import { ReviewPanel } from "@/components/review-panel";
import { gradeEssay } from "@/lib/review-actions";
import { AiDraftForm, ImportForm, ItemActions, ItemForm } from "./items/item-forms";
import { createItem, importItems } from "./items/actions";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { renderUI, translator } from "@/test/intl";

const { refresh, push, toast } = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn(), toast: vi.fn() }));
vi.mock("next/cache", () => ({ refresh }));
vi.mock("next/navigation", () => ({ redirect: push, notFound: vi.fn() }));
vi.mock("next/headers", () => ({
  cookies: async () =>
    new Map([
      ["tavan_session", { value: "session-fixture" }],
      ["tavan_org", { value: "org-fixture" }],
    ]),
}));
let reviewLocale: "en" | "fa" = "en";
vi.mock("next-intl/server", () => ({
  getLocale: async () => reviewLocale,
  getTranslations: async (namespace?: string) => translator(namespace, reviewLocale),
}));
vi.mock("@/lib/env", () => ({ env: () => ({ API_INTERNAL_URL: "https://tavan.test" }) }));
vi.mock("@/i18n/navigation", () => ({ Link: "a", useRouter: () => ({ push }) }));
vi.mock("@resana/ui/toast", () => ({ toast }));

const transport = vi.fn<typeof fetch>();
const reply = (payload: unknown, status = 200) => transport.mockResolvedValueOnce(Response.json(payload, { status }));
const opts = () => transport.mock.calls.at(-1)![1]!;
const body = () => JSON.parse(String(opts().body));
function form(fields: Record<string, string>) {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) data.set(name, value);
  return data;
}
function field(name: string, value: string) {
  fireEvent.change(document.querySelector("[name=" + name + "]")!, { target: { value } });
}
beforeEach(() => {
  reviewLocale = "en";
  vi.clearAllMocks();
  transport.mockReset();
  vi.stubGlobal("fetch", transport);
});
afterEach(() => {
  vi.unstubAllGlobals();
});

const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const refreshed = (n = 1) => waitFor(() => expect(refresh).toHaveBeenCalledTimes(n));

it("retains an invalid numeric item while the author corrects the key", async () => {
  renderUI(<ItemForm />, "en");
  field("type", "numeric");
  field("body_md", "Synthetic example");
  field("skill", "a، b, c");
  field("key", "—");
  click("Save draft");
  await screen.findByText("Enter a numeric answer.");
  expect(transport).not.toHaveBeenCalled();
  expect(screen.getByDisplayValue("Synthetic example")).toBeVisible();
  field("key", "۲٫۵");
  reply({ id: "item-1" });
  click("Save draft");
  await refreshed();
  expect(body()).toMatchObject({
    type: "numeric",
    key: { value: 2.5, tolerance: 0 },
    lang: "en",
    skill_ids: ["a", "b", "c"],
  });
});

it.each([
  ["mcq_multi", { options: "*a\nb\n*c" }, { key: { correct: ["a", "c"] } }],
  ["mcq_single", { options: "a\n*b" }, { key: { correct: ["b"] }, options: [{ text_md: "a" }, { text_md: "b" }] }],
  [
    "essay",
    { options: "A|۵\nB" },
    {
      rubric: {
        criteria: [
          { id: "c1", max: 5 },
          { id: "c2", max: 3 },
        ],
      },
    },
  ],
  ["short", { key: "one |  | two" }, { key: { accepted: ["one", "two"] } }],
] as const)("maps author input for %s to the correct scoring format", async (type, fields, expected) => {
  reply({ id: "new" });
  expect(await createItem(form({ type, body_md: "نمونه", ...fields }))).toMatchObject({
    ok: true,
    data: { id: "new" },
  });
  expect(body()).toMatchObject({ ...expected, lang: "fa" });
});

it.each(["en", "fa"] as const)(
  "sends all short-answer spellings under the grader's accepted key (%s)",
  async (lang) => {
    reviewLocale = lang;
    reply({ id: "short" });
    await createItem(form({ type: "short", body_md: "Name this city.", key: " Tehran | تهران |  " }));
    expect(body().key).toEqual({ accepted: ["Tehran", "تهران"] });
  },
);

it("keeps an eleventh choice for correction instead of saving an incomplete answer key", async () => {
  renderUI(<ItemForm />, "en");
  field("type", "mcq_multi");
  field("body_md", "Choose all the correct rows.");
  const options = ["*A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "*K"];
  field("options", options.join("\n"));
  reply({ id: "multi" });
  click("Save draft");
  expect(await screen.findByText(/at most 10 options/i)).toBeVisible();
  expect(transport).not.toHaveBeenCalled();
  expect(document.querySelector("[name=options]")).toHaveValue(options.join("\n"));
  options.splice(9, 1);
  field("options", options.join("\n"));
  click("Save draft");
  await refreshed();
  expect(body().options).toHaveLength(10);
  expect(body().options[9]).toEqual({ id: "j", text_md: "K" });
  expect(body().key).toEqual({ correct: ["a", "j"] });
});

it.each(["1,2", "۱٬۲", "1 2", "2,50", "2.3.4"])("does not turn %s into another numeric answer", async (key) => {
  reply({ id: "item" });
  const save = (value: string) => createItem(form({ type: "numeric", body_md: "Calculate the total.", key: value }));
  expect(await save(key)).toMatchObject({ ok: false, error: { status: 422, fields: { key: expect.any(String) } } });
  expect(transport).not.toHaveBeenCalled();
  expect(await save("−۱٬۲۵۰٫۵")).toMatchObject({ ok: true });
  expect(body().key).toEqual({ value: -1250.5, tolerance: 0 });
});

it.each(["Clarity|0", "Detail|1,5", "Detail|five", "Detail|", "A|2|4", "B|-1", "C|101"])(
  "rejects a malformed maximum without grading the draft out of three (%s)",
  async (options) => {
    reviewLocale = "fa";
    reply({ id: "essay" });
    const save = (rows: string) =>
      createItem(form({ type: "essay", body_md: "Explain your reasoning.", options: rows }));
    expect(await save(options)).toMatchObject({
      ok: false,
      error: { status: 422, fields: { options: expect.stringMatching(/معیار/) } },
    });
    expect(transport).not.toHaveBeenCalled();
    expect(await save("وضوح|۲٫۵\n\nDetail")).toMatchObject({ ok: true });
    expect(body().rubric.criteria).toEqual([
      { id: "c1", title: "وضوح", max: 2.5 },
      { id: "c2", title: "Detail", max: 3 },
    ]);
  },
);

it.each([
  ["draft", "Submit for review", "submit-review", false],
  ["active", "Retire", "retire", false],
  ["active", "Bias check", "bias-lint", false],
  ["in_review", "Approve", "approve", false],
  ["in_review", "I review it myself", "approve", true],
  ["in_review", "Reject", "reject", false],
] as const)("offers the appropriate organisation action for %s · %s", async (status, label, action, self) => {
  renderUI(<ItemActions status={status} id="item1" selfReview={self} />, "en");
  reply({});
  click(label);
  await refreshed();
  expect(transport.mock.calls[0]![0]).toBe("https://tavan.test/v1/items/item1/" + action);
  expect(body()).toEqual(action === "approve" ? { self_review: self } : {});
});

it("requests the selected language, counts returned drafts and labels them as awaiting review", async () => {
  renderUI(<AiDraftForm assessments={[{ id: "a1", title: "Data" }]} />, "en");
  field("count", "۳");
  field("skill", "Data");
  expect(screen.getByText(/reviewer must approve/)).toBeVisible();
  expect(transport).not.toHaveBeenCalled();
  reply([{ id: "d1" }, { id: "d2" }]);
  click("Generate");
  expect(await screen.findByRole("status")).toHaveTextContent("2 drafts created");
  expect(body()).toEqual({ locale: "en", count: 3, skill: "Data" });
  expect(transport).toHaveBeenCalledTimes(1);
  reply({ title: "Paused" }, 503);
  await waitFor(() => expect(screen.getByRole("button", { name: "Generate" })).toBeEnabled());
  click("Generate");
  await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ tone: "danger" })));
  expect(screen.queryByText("2 drafts created")).toBeNull();
});

it("shows only the failed CSV row numbers and drops the report when the user chooses another file", async () => {
  renderUI(<ImportForm />, "en");
  const input = document.querySelector<HTMLInputElement>("input[type=file]")!;
  const report = {
    accepted: 1,
    total: 2,
    rows: [
      { row: 1, ok: true },
      { row: 2, ok: false, error: "row-private" },
    ],
  };
  // jsdom does not populate multipart data for a file input from fireEvent.change.
  const original = FormData;
  class UploadForm extends original {
    constructor(owner?: HTMLFormElement) {
      super(owner);
      if (owner?.contains(input)) this.set("file", new File(["sample"], "sample.csv"));
    }
  }
  vi.stubGlobal("FormData", UploadForm);
  reply(report);
  fireEvent.submit(screen.getByRole("form"));
  await refreshed();
  expect(screen.getByRole("status")).toHaveTextContent("Imported 1 · Rows with errors 1");
  expect(screen.getByRole("status")).toHaveTextContent("again · 2");
  expect(screen.queryByText(/row-private/)).toBeNull();
  fireEvent.change(input, { target: { files: [new File(["next"], "next.csv")] } });
  expect(screen.queryByRole("status")).toBeNull();
});

it("does not report malformed CSV responses as successful imports", async () => {
  const data = form({ _idem: "one-upload" });
  expect(await importItems(data)).toMatchObject({ ok: false });
  data.set("file", new File(["sample"], "draft.csv"));
  reply({});
  expect(await importItems(data)).toMatchObject({ ok: false, error: { status: 502 } });
  reply({ title: "File too large" }, 422);
  expect(await importItems(data)).toMatchObject({ ok: false, error: { title: "File too large" } });
  expect(refresh).not.toHaveBeenCalled();
  expect(opts().headers).toMatchObject({ "Idempotency-Key": "one-upload", "X-Resana-Org": "org-fixture" });
});

it("accepts a Persian decimal human grade distinct from an AI suggestion and releases the claim", async () => {
  reply({
    id: "task1",
    kind: "essay_grade",
    attempt_id: "attempt1",
    status: "claimed",
    questions: [
      {
        item_id: "i1",
        body_md: "Sample",
        answer: { text: "Synthetic" },
        grades: [
          { id: "g1", source: "ai_suggested", total: 1 },
          { id: "g2", source: "human", total: 0 },
        ],
        rubric: { criteria: [{ id: "c1", title: "Detail", max: 5 }] },
      },
    ],
  });
  renderUI(await ReviewPanel({ taskId: "task1" }), "en");
  expect(screen.getByText("AI suggestion")).toBeVisible();
  expect(screen.getByText("Synthetic")).toBeVisible();
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  field("score_c1", "۲٫۵");
  field("reason", "Specific detail justified a change");
  reply({ id: "g3" });
  click("Save grade");
  await refreshed();
  expect(body()).toMatchObject({ item_id: "i1", confirm: false, criteria: [{ id: "c1", score: 2.5 }] });
  reply({});
  click("Release");
  await refreshed(2);
  expect(String(transport.mock.calls.at(-1)![0])).toMatch(/task1\/release$/);
});

it.each(["invalid", "۱۰۱", "-1", "1,2"])("rejects %s before serializing a score", async (score) => {
  expect(await gradeEssay(form({ score_test: score }))).toMatchObject({ ok: false, error: { status: 422 } });
  expect(transport).not.toHaveBeenCalled();
});

it.each(["en", "fa"] as const)(
  "labels each keyboard-accessible comparison in %s without changing spacing",
  async (locale) => {
    reviewLocale = locale;
    const source = "  " + "sample  ".repeat(60) + "\n  end";
    reply({ id: "task1", kind: "integrity", subject_id: "attempt1", status: "open" });
    reply({
      signals: [],
      candidate_statements: [],
      similarity_matches: [{ code: source, other_code: "other" }],
      decisions: [],
    });
    renderUI(await ReviewPanel({ taskId: "task1" }), locale);
    const expected = locale === "fa" ? ["کد متقاضی", "کد مقایسه"] : ["Candidate code", "Comparison code"];
    const groups = screen.getAllByRole("group");
    expect(groups).toHaveLength(2);
    for (const [i, block] of groups.entries()) {
      expect(block).toHaveAccessibleName(new RegExp(expected[i]!));
      expect(block).toHaveAttribute("dir", "ltr");
      expect(block.tabIndex).toBe(0);
      block.focus();
      expect(block).toHaveFocus();
      expect(block.textContent).toBe(i === 0 ? source : "other");
    }
    expect(transport).toHaveBeenCalledTimes(2);
  },
);

it("loads evidence and sends a decision only after a reviewer explicitly submits", async () => {
  reply({ id: "task1", kind: "integrity", subject_id: "attempt1", status: "open" });
  reply({
    signals: [{ type: "note", value: 1 }],
    candidate_statements: [{ id: "s", text: "Synthetic explanation" }],
    similarity_matches: [{ code: "first", other_code: "second" }],
    decisions: [{ id: "d", decision: "cleared", reason: "Earlier" }],
  });
  renderUI(await ReviewPanel({ taskId: "task1" }), "en");
  expect(screen.getByText("Synthetic explanation")).toBeVisible();
  expect(screen.getByText("second")).toBeVisible();
  expect(transport).toHaveBeenCalledTimes(2);
  reply({});
  click("Claim");
  await refreshed();
  expect(String(transport.mock.calls.at(-1)![0])).toMatch(/task1\/claim$/);
  reply({});
  field("reason", "Synthetic review");
  click("Record decision");
  await refreshed(2);
  expect(body()).toEqual({ decision: "cleared", reason: "Synthetic review" });
});

it("keeps an appeal decision distinct from an integrity decision", async () => {
  reply({ id: "task1", kind: "appeal", subject_id: "appeal1", status: "claimed" });
  renderUI(await ReviewPanel({ taskId: "task1" }), "en");
  reply({});
  field("outcome", "overturned");
  field("reason", "Synthetic review");
  click("Record decision");
  await refreshed();
  expect(body()).toEqual({ outcome: "overturned", reason: "Synthetic review" });
  expect(String(transport.mock.calls.at(-1)![0])).toMatch(/appeals\/appeal1\/decisions$/);
});

it.each([true, false])("hides unavailable reviewer material without a record disclosure (%s)", async (missingTask) => {
  if (!missingTask) reply({ id: "task1", kind: "integrity", attempt_id: "attempt1", status: "closed" });
  reply({}, 403);
  renderUI(await ReviewPanel({ taskId: "task1" }), "en");
  expect(screen.getByText(/does not exist/)).toBeVisible();
  expect(screen.queryByRole("button")).toBeNull();
});
