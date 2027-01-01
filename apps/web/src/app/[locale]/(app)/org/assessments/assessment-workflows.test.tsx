import { DraftParts } from "./[id]/draft-parts";
import { Compare } from "./[id]/results/compare";
import { BuilderForm } from "./new/builder-form";
import { inviteCandidates, inviteFromCsv } from "./[id]/invite/actions";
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
vi.mock("next-intl/server", () => ({
  getLocale: async () => "en",
  getTranslations: async (namespace?: string) => translator(namespace, "en"),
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
  vi.clearAllMocks();
  transport.mockReset();
  vi.stubGlobal("fetch", transport);
});
afterEach(() => {
  vi.unstubAllGlobals();
});

const id = "asm_" + "1".repeat(26);
const testId = "tst_" + "2".repeat(26);
const added = {
  id: testId,
  version: 2,
  title_en: "Added",
  title_fa: "جدید",
  question_count: 4,
  duration_min: 23,
  skill_id: "skill",
  has_coding: false,
};
const draft = { status: "draft", version: 3, components: [{ id: "c1", minutes: 20 }] };
const button = (name: string) => screen.getByRole("button", { name });
const click = (name: string) => fireEvent.click(button(name));
const ready = (name: string) => waitFor(() => expect(button(name)).toBeEnabled());

async function editParts() {
  reply({
    items: [
      added,
      { ...added, id: "long", duration_min: 170, title_en: "Long" },
      { ...added, id: "off", code_off: true, title_en: "Third" },
    ],
    next_cursor: "page-2",
  });
  renderUI(
    <DraftParts id={id} version={3} fa={false} parts={[{ key: "keep:c1", title: "Writing", minutes: 20 }]} />,
    "en",
  );
  click("Edit parts");
  await ready("Add Added");
}

it("resolves versioned catalogue choices against the authenticated draft and preserves order", async () => {
  await editParts();
  expect(opts().headers).not.toHaveProperty("Authorization");
  expect(button("Save parts")).toBeDisabled();
  expect(button("Exceeds limit Long")).toBeDisabled();
  expect(button("Coding disabled Third")).toBeDisabled();
  click("Add Added");
  expect(screen.getByRole("status")).toHaveTextContent("2 of 10 parts · 43 of 180 minutes");
  expect(button("Selected Added")).toBeDisabled();
  click("Move down Writing");
  expect(button("Move up Added")).toBeDisabled();
  click("Move up Writing");
  expect(button("Move up Writing")).toBeDisabled();
  click("Move up Added");
  reply(draft);
  reply(added);
  reply({ version: 4 });
  click("Save parts");
  await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
  expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: "Draft parts saved" }));
  expect(opts().method).toBe("PATCH");
  expect(opts().headers).toMatchObject({ "If-Match": '"3"', "X-Resana-Org": "org-fixture" });
  expect(body().components).toMatchObject([{ id: "c2", test_id: testId, test_version: 2 }, { id: "c1" }]);
});

it("keeps the submitted search for pagination, resets it on All tests and abandons unsaved edits", async () => {
  await editParts();
  const search = screen.getByRole("searchbox");
  fireEvent.change(search, { target: { value: "  skills  " } });
  reply({ items: [added], next_cursor: "more" });
  click("Search");
  await waitFor(() => expect(button("Search")).toBeEnabled());
  fireEvent.change(search, { target: { value: "different" } });
  reply({ items: [] });
  click("Next page");
  await screen.findByText("No matching tests.");
  await ready("All tests");
  const url = new URL(String(transport.mock.calls.at(-1)![0]));
  expect([url.searchParams.get("q"), url.searchParams.get("cursor")]).toEqual(["skills", "more"]);
  reply({}, 503);
  click("All tests");
  expect(await screen.findByRole("alert")).toHaveTextContent("Tests could not be loaded");
  await ready("Remove Writing");
  expect(search).toHaveValue("");
  click("Remove Writing");
  expect(button("Save parts")).toBeDisabled();
  click("Cancel");
  expect(screen.getByText("1. Writing")).toBeVisible();
});

it.each([
  [412, "has changed"],
  [404, "no longer available"],
  [503, "Save unconfirmed"],
] as const)("retains choices after %s instead of assuming success", async (status, message) => {
  await editParts();
  click("Add Added");
  reply(draft);
  reply(added);
  reply({}, status);
  click("Save parts");
  expect(await screen.findByRole("alert")).toHaveTextContent(message);
  expect(button("Selected Added")).toBeDisabled();
  await ready("Save parts");
  expect(refresh).not.toHaveBeenCalled();
});

it("recovers a Persian empty draft after an interrupted first lookup", async () => {
  transport.mockRejectedValueOnce(new Error("interrupted"));
  renderUI(<DraftParts id={id} version={3} fa parts={[]} />);
  click("افزودن آزمون");
  expect(await screen.findByRole("alert")).toHaveTextContent("بارگذاری نشدند");
  await ready("جست‌وجو");
  reply({ items: [added] });
  click("جست‌وجو");
  await ready("افزودن Added");
  click("افزودن Added");
  expect(screen.getByRole("status")).toHaveTextContent("۲۳");
  transport.mockRejectedValueOnce(new Error("interrupted"));
  click("ذخیرهٔ بخش‌ها");
  expect(await screen.findByRole("alert")).toHaveTextContent("ذخیره تأیید نشد");
  await ready("لغو");
  click("لغو");
  expect(button("افزودن آزمون")).toBeEnabled();
});

it("sends only visible suggestions once and preserves the hiring team's publication choice", async () => {
  const tests = [
    { id: testId, title: "Math", minutes: 25 },
    { id: "second", title: "Writing", minutes: 40 },
  ];
  renderUI(<BuilderForm tests={tests} templates={[{ id: "tpl", title: "Role" }]} />, "en");
  field("job_text", "Needs financial skills");
  reply({ suggestions: [{ test_id: testId }, { test_id: testId }, { test_id: "old" }, {}] });
  click("Suggest");
  const math = screen.getByRole("checkbox", { name: /Math/ });
  await waitFor(() => expect(math).toBeChecked());
  expect(body()).toEqual({ text: "Needs financial skills", locale: "en" });
  const writing = screen.getByRole("checkbox", { name: /Writing/ });
  fireEvent.click(writing);
  expect(screen.getByRole("alert")).toHaveTextContent("65");
  field("max_minutes", "٦٢");
  expect(screen.getByRole("alert")).toHaveTextContent("62");
  field("max_minutes", "60.5");
  expect(screen.queryByRole("alert")).toBeNull();
  field("max_minutes", "۷۰");
  expect(screen.queryByRole("alert")).toBeNull();
  fireEvent.click(writing);
  field("title", "Data role");
  field("ai_policy", "allowed_with_disclosure");
  reply({ id });
  click("Create assessment");
  await waitFor(() => expect(push).toHaveBeenCalledWith("/org/assessments/" + id));
  expect(body()).toEqual({
    title: "Data role",
    test_ids: [testId],
    role_template_id: null,
    ai_policy: "allowed_with_disclosure",
    max_minutes: 70,
    publish: false,
  });
});

it.each([
  [{ test_ids: ["missing"] }, 200, "info"],
  [{}, 503, "danger"],
] as const)("retains a manual choice after an unusable suggestion %j", async (data, status, tone) => {
  renderUI(<BuilderForm tests={[{ id: testId, title: "Math", minutes: 20 }]} templates={[]} />, "en");
  field("job_text", "Needs financial skills");
  const math = screen.getByRole("checkbox", { name: /Math/ });
  // The publish checkbox is a separate action.
  fireEvent.click(math);
  reply(data, status);
  click("Suggest");
  await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ tone })));
  expect(math).toBeChecked();
  expect(push).not.toHaveBeenCalled();
});

it.each(["description", "selection", "template"])(
  "keeps a newer %s edit when a suggestion returns late",
  async (edit) => {
    const tests = [
      { id: testId, title: "Math", minutes: 25 },
      { id: "second", title: "Writing", minutes: 30 },
    ];
    const delayed = Promise.withResolvers<Response>();
    transport.mockReturnValueOnce(delayed.promise);
    renderUI(<BuilderForm tests={tests} templates={[{ id: "tpl", title: "Role" }]} />, "en");
    const math = screen.getByRole("checkbox", { name: /Math/ });
    const writing = screen.getByRole("checkbox", { name: /Writing/ });
    field("job_text", "Prepare financial statements");
    click("Suggest");
    await waitFor(() => expect(transport).toHaveBeenCalledTimes(1));
    if (edit === "description") field("job_text", "Write and review release notes");
    if (edit === "selection") fireEvent.click(writing);
    if (edit === "template") field("role_template_id", "tpl");
    delayed.resolve(Response.json({ test_ids: [testId] }));
    await ready("Suggest");
    expect(math).not.toBeChecked();
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ tone: "info" }));
    if (edit === "selection") expect(writing).toBeChecked();
    if (edit === "description") expect(screen.getByDisplayValue("Write and review release notes")).toBeVisible();
    if (edit === "template") expect(screen.getByDisplayValue("Role")).toBeVisible();
    reply({ test_ids: ["second"] });
    click("Suggest");
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ tone: "success" })));
    expect(writing).toBeChecked();
    expect(math).not.toBeChecked();
    expect(push).not.toHaveBeenCalled();
  },
);

it("uses the API length limits on both builder forms", () => {
  renderUI(<BuilderForm tests={[]} templates={[]} />, "en");
  const ad = document.querySelector('[name="job_text"]')!;
  const title = document.querySelector('[name="title"]')!;
  expect(ad).toHaveAttribute("minlength", "20");
  expect(ad).toHaveAttribute("maxlength", "20000");
  expect(title).toHaveAttribute("minlength", "3");
  expect(title).toHaveAttribute("maxlength", "200");
});

it("binds comparison scores to the selected people and discards them on a selection change", async () => {
  const rows = Array.from({ length: 6 }, (_, n) => ({ id: String(n), name: "Person " + n }));
  renderUI(
    <Compare assessmentId={id} rows={rows}>
      Original table
    </Compare>,
    "en",
  );
  const pick = screen.getAllByRole("checkbox");
  const compare = screen.getByRole("button");
  fireEvent.click(pick[0]!);
  expect(compare).toBeDisabled();
  pick.slice(1, 5).forEach((item) => fireEvent.click(item));
  expect(pick[5]).toBeDisabled();
  const delayed = Promise.withResolvers<Response>();
  transport.mockReturnValueOnce(delayed.promise);
  fireEvent.click(compare);
  await waitFor(() => expect(pick[0]).toBeDisabled());
  expect(body()).toEqual({ attempt_ids: ["0", "1", "2", "3", "4"] });
  delayed.resolve(
    Response.json({
      columns: [{ id: "s", title: "Stage" }],
      rows: [{ attempt_id: "0", candidate: "Person 0", scaled: 91.6, sections: [{ id: "s", scaled: null }] }],
    }),
  );
  expect(await screen.findByText("92")).toBeVisible();
  expect(screen.getByText("—")).toBeVisible();
  await waitFor(() => expect(screen.getByRole("checkbox", { name: "Select Person 0" })).toBeEnabled());
  fireEvent.click(screen.getByRole("checkbox", { name: "Select Person 0" }));
  await waitFor(() => expect(screen.queryByText("92")).toBeNull());
  expect(screen.getByText("Original table")).toBeVisible();
  expect(screen.getByRole("checkbox", { name: "Select Person 5" })).toBeEnabled();
});

const invitations = {
  items: [{ link: "https://tavan.test/i", candidate: { name: "First" } }, { link: "https://tavan.test/j" }, {}],
  quota: { employer_attempts_remaining: 7 },
  skipped: [{ row: 4, reason: "duplicate" }],
};

it("parses Persian and Latin separators and returns a quota and skipped rows for review", async () => {
  const input = form({
    id,
    rows: "First,first@example.test,ref\nSecond،000\nThird\n ",
    deadline_days: "۳",
    _idem: "once",
  });
  reply(invitations);
  const result = await inviteCandidates(input);
  expect(body()).toMatchObject({
    channel: "link",
    candidates: [
      { name: "First", email: "first@example.test", external_ref: "ref" },
      { name: "Second", phone: "000" },
      { name: "Third" },
    ],
  });
  expect(opts().headers).toMatchObject({ "Idempotency-Key": "once" });
  expect(new Date(body().deadline_at).getTime() - Date.now()).toBeGreaterThan(2.99 * 86400000);
  expect(result).toMatchObject({
    ok: true,
    data: { sent: 3, remaining: 7, links: [{ name: "First" }, { name: "2" }], skipped: invitations.skipped },
  });
});

it("blocks blank candidates and surfaces declined CSV uploads without issuing an extra invite", async () => {
  const input = form({ id, rows: " ,," });
  expect(await inviteCandidates(input)).toMatchObject({ ok: false });
  expect(await inviteFromCsv(input)).toMatchObject({ ok: false });
  expect(transport).not.toHaveBeenCalled();
  input.set("file", new File(["sample"], "draft.csv"));
  reply({ title: "Quota" }, 409);
  expect(await inviteFromCsv(input)).toMatchObject({ ok: false, error: { status: 409, title: "Quota" } });
  reply(invitations);
  expect(await inviteFromCsv(input)).toMatchObject({ ok: true, data: { remaining: 7 } });
  expect(opts().headers).toMatchObject({ "X-Resana-Org": "org-fixture" });
  expect(opts().body).toBeInstanceOf(FormData);
});
