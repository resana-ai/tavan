import "fake-indexeddb/auto";
import { UIProvider } from "@resana/ui/provider";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { CheckScreen } from "@/app/[locale]/a/[attemptId]/check/check-screen";
import { DoneScreen } from "@/app/[locale]/a/[attemptId]/done/done-screen";
import { ReviewScreen } from "@/app/[locale]/a/[attemptId]/review/review-screen";
import { RulesScreen } from "@/app/[locale]/a/[attemptId]/rules/rules-screen";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { requestAccommodation } from "@/lib/start-actions";
import type { Item, SectionBundle, SectionInfo } from "@/lib/types";
import { CodePanel } from "./code-panel";
import { ExamChrome, ExamPages } from "./exam-chrome";
import { QuestionScreen } from "./question-screen";

const router = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn(), path: "/a/att_private/check" }));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => router, usePathname: () => router.path, Link: "a" }));
vi.mock("@/lib/start-actions", () => ({ requestAccommodation: vi.fn() }));
vi.mock("./attempt-provider", () => ({ useAttempt: () => session }));
vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));
// Exercise the panel callbacks in jsdom. This test never launches a compiler or a real exam.
vi.mock("./code-editor", () => ({
  CodeEditor: ({
    label,
    value,
    readOnly,
    onPaste,
    onChange,
  }: {
    label: string;
    value: string;
    readOnly: boolean;
    onPaste: (n: number) => void;
    onChange: (v: string) => void;
  }) => (
    <textarea
      aria-label={label}
      value={value}
      readOnly={readOnly}
      onPaste={() => onPaste(35)}
      onChange={(e) => onChange(e.target.value)}
    />
  ),
}));

function section(index = 0): SectionInfo {
  return {
    index,
    id: "s" + index,
    title: "Part " + (index + 1),
    item_count: 1,
    minutes: 10,
    timed: false,
    calculator: false,
    coding: false,
    closed: false,
    closes_at: null,
  };
}
function item(type: Item["type"], n = 0): Item {
  return {
    id: "q" + n,
    version: 2,
    n,
    type,
    body_md: "**Work sample**\n\nDescribe the chosen `step`.",
    options: [
      { id: "a", text_md: "Option A" },
      { id: "b", text_md: "Option B" },
    ],
    attachments: [],
    alt_text: "Sample work",
    points: 1,
    title: "Question",
    calculator: false,
    coding:
      type === "code" || type === "sql"
        ? {
            languages: ["python", "javascript"],
            starter_code: { python: "initial", javascript: "start" },
            sample_tests: [{ id: "sample1", input: "first", expected: "second" }],
          }
        : null,
  };
}
function bundle(...types: Item["type"][]): SectionBundle {
  return { section: section(), items: types.map((v, i) => item(v, i)), saved: {}, version: 1 };
}

function setup() {
  return {
    attempt: {
      id: "att_private",
      status: "in_progress",
      mode: "employer",
      answered: 0,
      sections: [section()],
      run_limit: 2,
      runs_used: 0,
      tools: { calculator: false },
      time_remaining_s: 900,
      signals: ["paste", "tab_hidden"],
      ai_policy: "not_allowed",
    },
    sync: { status: "saved", pending: 0 },
    store: {} as object | null,
    marked: new Set<string>(),
    locked: false,
    offline: false,
    remaining: 90 as number | null,
    credit: 600,
    lowBandwidth: false,
    rtt: 20 as number | null,
    save: vi.fn(),
    mark: vi.fn(),
    report: vi.fn(),
    submit: vi.fn(),
    signal: vi.fn(),
    net: vi.fn(),
    closeSection: vi.fn(),
    setLowBandwidth: vi.fn(),
    flush: vi.fn(),
    runsOff: false,
    sandboxUp: true,
    localAnswers: vi.fn().mockResolvedValue(new Map()),
  };
}
let session = setup();
const id = "att_private";
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const page = (node: ReactNode, locale: "fa" | "en" = "en") => (
  <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : fa} timeZone="Asia/Tehran">
    <UIProvider locale={locale}>{node}</UIProvider>
  </NextIntlClientProvider>
);
const question = (exam: SectionBundle, n = 0) => <QuestionScreen bundle={exam} attemptId={id} n={n} section={0} />;
const saved = (answer: unknown, version = 1) => ({
  answer,
  version,
  language: null,
  codes: {},
  code: null,
  marked: false,
});
const local = (answer: unknown, dirty = false, version = 1) => ({ body: { answer }, dirty, version });

beforeEach(() => {
  session = setup();
  router.path = "/a/att_private/check";
  vi.stubGlobal("innerWidth", 1320);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
  vi.restoreAllMocks();
  localStorage.clear();
});

it.each(["short", "essay", "numeric"] as const)(
  "opens the latest %s, keeps its version, and removes a cleared answer from navigation",
  async (kind) => {
    const exam = bundle(kind, "short");
    const rendered = kind === "numeric" ? "0" : "Previous draft";
    const key = kind === "numeric" ? "value" : "text";
    exam.saved.q0 = saved({ [key]: rendered }, 3);
    session.localAnswers.mockResolvedValue(new Map([["q0", local({ [key]: "old edit" }, false, 2)]]));
    render(page(question(exam)));
    const box = await screen.findByDisplayValue(rendered);
    expect(screen.getByRole("link", { name: "1 ✓" })).toHaveAttribute("aria-current", "step");
    fireEvent.change(box, { target: { value: "  " } });
    expect(session.save).toHaveBeenLastCalledWith("q0", 0, { answer: { [key]: "  " } }, 3);
    expect(screen.getByRole("link", { name: "1" })).toBeVisible();
    fireEvent.click(button(en.exam.mark));
    expect(session.mark).toHaveBeenCalledWith("q0", true);
    expect(button(en.exam.previous)).toBeDisabled();
    fireEvent.click(button(en.exam.next));
    expect(router.push).toHaveBeenCalledWith("/a/att_private/s/0/q/1");
    expect(screen.getByText("step").tagName).toBe("CODE");
  },
);

it("restores dirty and newer revisions, including a cleared multi-choice response", async () => {
  const exam = bundle("mcq_multi", "essay", "short");
  exam.saved.q0 = saved({ choice_ids: ["a"] }, 5);
  session.marked.add("q0");
  session.localAnswers.mockResolvedValue(
    new Map<string, ReturnType<typeof local> & { rejected?: string }>([
      ["q0", local({ choice_ids: [] }, true, 5)],
      ["q1", local({ text: "draft" }, false, 2)],
      ["q2", { ...local({ text: "review" }), rejected: "check" }],
    ]),
  );
  render(page(question(exam)));
  const a = await screen.findByRole("checkbox", { name: "Option A" });
  expect(a).not.toBeChecked();
  expect(screen.getByRole("link", { name: "1 ⚑" })).toBeVisible();
  expect(screen.getByRole("link", { name: "2 ✓" })).toBeVisible();
  fireEvent.click(a);
  fireEvent.click(screen.getByRole("checkbox", { name: "Option B" }));
  fireEvent.click(a);
  expect(session.save).toHaveBeenLastCalledWith("q0", 0, { answer: { choice_ids: ["b"] } }, 5);
  fireEvent.click(button(en.exam.unmark));
  expect(session.mark).toHaveBeenCalledWith("q0", false);
});

it("prevents edits in closed sections and keeps the final review available", async () => {
  session.attempt.sections[0]!.closed = true;
  session.lowBandwidth = true;
  render(page(question(bundle("short", "mcq_single"), 1)));
  expect(await screen.findByRole("radio", { name: "Option A" })).toBeDisabled();
  expect(screen.getByText(en.exam.sectionClosed)).toBeVisible();
  expect(screen.getByRole("link", { name: en.exam.review })).toHaveAttribute("href", "/a/att_private/review");
  expect(screen.queryByRole("textbox")).toBeNull();
  fireEvent.click(button(en.exam.previous));
  expect(router.push).toHaveBeenCalledWith("/a/att_private/s/0/q/0");
});

it("does not open the next timed section before human confirmation", async () => {
  session.attempt.sections = [{ ...section(), timed: true, calculator: true }, section(1)];
  render(page(question(bundle("mcq_single"))));
  fireEvent.click(await screen.findByRole("radio", { name: "Option A" }));
  expect(session.save).toHaveBeenCalledWith("q0", 0, { answer: { choice_ids: ["a"] } }, 0);
  fireEvent.click(button(en.exam.closeSection));
  expect(session.closeSection).not.toHaveBeenCalled();
  fireEvent.click(button(en.exam.closeNow));
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/a/att_private/s/1/q/0"));
  expect(session.closeSection).toHaveBeenCalledWith(0);
});

it("keeps a failed report editable and lets navigation continue after acknowledgement", async () => {
  session.attempt.sections.push(section(1));
  session.report.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  render(page(question(bundle("essay"))));
  await screen.findByPlaceholderText(en.exam.answerPlaceholder);
  fireEvent.click(button(en.exam.reportItem));
  const reportDialog = await screen.findByRole("alertdialog");
  expect(reportDialog).toHaveAccessibleDescription(en.exam.reportHelp);
  const dialog = within(reportDialog);
  expect(dialog.getByRole("combobox").closest("p")).toBeNull();
  fireEvent.change(dialog.getByRole("combobox"), { target: { value: "ambiguous" } });
  const note = dialog.getByRole("textbox");
  expect(note).toHaveAttribute("maxlength", "1000");
  fireEvent.change(note, { target: { value: "Two similar options." } });
  fireEvent.click(button(en.exam.reportSend));
  expect(await dialog.findByRole("alert")).toHaveTextContent(en.exam.reportFailed);
  expect(note).toHaveValue("Two similar options.");
  fireEvent.click(button(en.exam.reportSend));
  await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
  expect(session.report).toHaveBeenCalledWith("q0", "ambiguous", "Two similar options.");
  fireEvent.click(button(en.exam.nextSection));
  expect(router.push).toHaveBeenCalledWith("/a/att_private/s/1/q/0");
});

it("allows a retry after a storage read fails without marking the answer as empty", async () => {
  session.localAnswers
    .mockRejectedValueOnce(new Error("unavailable"))
    .mockResolvedValueOnce(new Map([["q0", local({ text: "typed offline" }, true)]]));
  render(page(question(bundle("essay"))));
  fireEvent.click(await screen.findByRole("button", { name: en.common.retry }));
  expect(await screen.findByDisplayValue("typed offline")).toBeVisible();
  expect(session.save).not.toHaveBeenCalled();
});

it("presents the attempt number with its transfer code and recovers from a failed request", async () => {
  vi.stubGlobal("innerWidth", 375);
  const exam = bundle("code");
  session.sync = { status: "queued", pending: 1 };
  session.net
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce({ status: 201, json: { code: "123456" } });
  const view = render(page(question(exam)));
  expect(await screen.findByText(en.exam.mobileCode)).toBeVisible();
  expect(button(en.exam.continueElsewhere)).toBeDisabled();
  expect(screen.getByRole("textbox", { name: en.code.editor })).toHaveAttribute("readonly");
  session.sync = { status: "saved", pending: 0 };
  view.rerender(page(question(exam)));
  fireEvent.click(button(en.exam.continueElsewhere));
  await screen.findByText(en.exam.resumeFailed);
  await waitFor(() => expect(button(en.exam.continueElsewhere)).toBeEnabled());
  fireEvent.click(button(en.exam.continueElsewhere));
  expect(await screen.findByText(id)).toBeVisible();
  expect(screen.getByText(/123456/)).toBeVisible();
  expect(router.push).not.toHaveBeenCalled();
});

it("checks current response versions and retries a sync failure within the confirmation dialog", async () => {
  const exam = bundle("short", "essay", "mcq_multi", "numeric");
  exam.section.item_count = exam.items.length;
  session.attempt.sections = [exam.section];
  exam.saved = {
    q0: saved({ text: "newer" }, 5),
    q1: saved({ text: " " }),
    q2: saved({ choice_ids: ["a"] }),
    q3: saved({ value: 0 }),
  };
  session.marked.add("q3");
  session.sync.pending = 2;
  session.localAnswers.mockResolvedValue(
    new Map([
      ["q0", local({ text: "" }, false, 1)],
      ["q2", local({ choice_ids: [] }, true, 2)],
    ]),
  );
  session.submit.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  render(page(<ReviewScreen attemptId={id} bundles={[exam]} />));
  expect(await screen.findByText("Answered: 2 of 4")).toBeVisible();
  const unanswered = within(screen.getByRole("region", { name: "Unanswered: 2" }));
  expect(unanswered.getByRole("link", { name: "Go to question 2" })).toHaveAttribute("href", "/a/att_private/s/0/q/1");
  expect(unanswered.getByRole("link", { name: "Go to question 3" })).toBeVisible();
  fireEvent.click(button(en.review.syncNow));
  expect(session.flush).toHaveBeenCalledTimes(1);
  fireEvent.click(button(en.review.submit));
  const dialog = within(await screen.findByRole("alertdialog"));
  fireEvent.click(dialog.getByRole("button", { name: en.review.submit }));
  await dialog.findByText(en.review.failed);
  await waitFor(() => expect(dialog.getByRole("button", { name: en.review.submit })).toBeEnabled());
  fireEvent.click(dialog.getByRole("button", { name: en.review.submit }));
  await waitFor(() => expect(dialog.getByRole("button", { name: en.review.submit })).toBeEnabled());
  expect(dialog.queryByText(en.review.failed)).toBeNull();
  expect(session.submit).toHaveBeenCalledTimes(2);
});

it.each(["empty", "missing", "wrong", "duplicate", "truncated"])(
  "retries a %s review without offering a partial submission",
  async (kind) => {
    const first = bundle("short");
    const last = bundle("numeric");
    last.section = section(1);
    last.items[0]!.id = "q1";
    session.attempt.sections = [first.section, last.section];
    const bundles =
      kind === "empty"
        ? []
        : kind === "missing"
          ? [first]
          : kind === "wrong"
            ? [last, first]
            : kind === "duplicate"
              ? [first, first]
              : [first, { ...last, items: [] }];
    const screenView = render(page(<ReviewScreen attemptId={id} bundles={bundles} />));
    expect(screen.queryByRole("button", { name: en.review.submit })).toBeNull();
    expect(screen.queryByText(/^Answered:/)).toBeNull();
    fireEvent.click(button(en.common.retry));
    expect(router.refresh).toHaveBeenCalledTimes(1);
    expect(session.submit).not.toHaveBeenCalled();
    screenView.rerender(page(<ReviewScreen attemptId={id} bundles={[first, last]} />));
    await waitFor(() => expect(button(en.review.submit)).toBeEnabled());
    expect(screen.getByText("Answered: 0 of 2")).toBeVisible();
  },
);

it("shows a failed read in the review and does not allow submission until it recovers", async () => {
  session.localAnswers.mockRejectedValueOnce(new Error("retry"));
  render(page(<ReviewScreen attemptId={id} bundles={[bundle("short")]} />));
  await screen.findByText(en.review.unreadable);
  expect(button(en.review.submit)).toBeDisabled();
  fireEvent.click(button(en.common.retry));
  await waitFor(() => expect(button(en.review.submit)).toBeEnabled());
});

it("distinguishes closed sections from missing data and never offers links back into them", async () => {
  const first = { ...section(0), timed: true, closed: true };
  const second = bundle("numeric");
  second.section = section(1);
  render(page(<ReviewScreen attemptId={id} sections={[first, second.section]} bundles={[second]} />));
  await waitFor(() => expect(button(en.review.submit)).toBeEnabled());
  expect(screen.getByText(en.review.closed.replace("{n}", "1"))).toBeVisible();
  expect(screen.getByText("Answered: 0 of 1")).toBeVisible();
  expect(screen.getByRole("link")).toHaveAttribute("href", "/a/att_private/s/1/q/0");
  expect(session.localAnswers).toHaveBeenCalledWith(1);
  expect(session.localAnswers).not.toHaveBeenCalledWith(0);
});

it("allows review of the final submission once all sections have closed", async () => {
  render(page(<ReviewScreen attemptId={id} sections={[{ ...section(), closed: true }]} bundles={[]} />));
  await waitFor(() => expect(button(en.review.submit)).toBeEnabled());
  expect(screen.queryByText(/^Answered:/)).toBeNull();
  expect(session.localAnswers).not.toHaveBeenCalled();
});

it("does not start an unopened timed section or submit silently from review", () => {
  render(page(<ReviewScreen attemptId={id} sections={[{ ...section(1), timed: true }]} bundles={[]} />));
  expect(screen.getByRole("link", { name: en.review.beginSection })).toHaveAttribute("href", "/a/att_private/s/1/q/0");
  expect(screen.queryByRole("button", { name: en.review.submit })).toBeNull();
  expect(session.localAnswers).not.toHaveBeenCalled();
});

it.each(["rejected", "locked", "closed"])("protects a %s session during review", async (status) => {
  session.sync.status = status;
  render(page(<ReviewScreen attemptId={id} bundles={[bundle("short")]} />));
  await waitFor(() => expect(button(en.review.submit)).toBeDisabled());
});

function editor(saved = {}) {
  return page(<CodePanel item={item("code")} section={0} readOnly={false} saved={saved} />);
}
function customInput() {
  fireEvent.click(screen.getByText(en.code.stdin));
  fireEvent.change(screen.getByRole("textbox", { name: en.code.stdin }), { target: { value: "custom" } });
}

it.each(["en", "fa"] as const)(
  "distinguishes and focuses each %s code output without changing the source",
  async (locale) => {
    const msg = locale === "fa" ? fa.code : en.code;
    const text = "  " + "sample  ".repeat(60) + "\n  end";
    session.net.mockResolvedValueOnce({
      status: 200,
      json: {
        status: "done",
        verdict: "WA",
        compile_output: "build",
        cases: [{ id: "example", verdict: "WA", stdout: text, expected: "expected", stderr: "failure" }],
      },
    });
    render(page(<CodePanel item={item("code")} section={0} readOnly={false} saved={{ code: "sample" }} />, locale));
    fireEvent.click(button(msg.run));
    await screen.findByText("build");
    fireEvent.click(screen.getByText(msg.sampleTests));
    const blocks = screen.getAllByRole("group").filter((el) => el.tagName === "PRE");
    expect(blocks.map((el) => el.textContent)).toEqual(["build", text, "expected", "failure", "first", "second"]);
    const names = new Set<string>();
    for (const block of blocks) {
      expect(block).toHaveAccessibleName(locale === "en" ? /[a-z]/i : /[آ-ی]/);
      expect(block).toHaveAttribute("dir", "ltr");
      expect(block.tabIndex).toBe(0);
      names.add(block.getAttribute("aria-label")!);
      block.focus();
      expect(block).toHaveFocus();
    }
    expect(names.size).toBe(6);
  },
);

it("retains per-language edits, reports paste size only, and honors the same quota for both run controls", async () => {
  session.attempt.run_limit = 1;
  session.net.mockResolvedValueOnce({
    status: 200,
    json: {
      status: "done",
      verdict: "WA",
      cases: [
        { id: "first", verdict: "WA", time_ms: 51, stdout: "got", expected: "wanted", stderr: "details" },
        { id: "second", verdict: "AC" },
      ],
    },
  });
  render(editor({ language: "python", code: "draft", codes: { javascript: "older" }, version: 5 }));
  const box = screen.getByRole("textbox", { name: en.code.editor });
  fireEvent.paste(box);
  expect(session.signal).toHaveBeenCalledWith("paste", 35, "q0");
  fireEvent.change(box, { target: { value: "mine" } });
  const language = screen.getByRole("combobox");
  fireEvent.change(language, { target: { value: "javascript" } });
  expect(box).toHaveValue("older");
  fireEvent.change(language, { target: { value: "python" } });
  expect(box).toHaveValue("mine");
  expect(session.save).toHaveBeenLastCalledWith(
    "q0",
    0,
    { language: "python", code: "mine", codes: { python: "mine", javascript: "older" } },
    5,
  );
  customInput();
  fireEvent.click(button(en.code.runCustom));
  await screen.findByText("wanted");
  expect(screen.getByText("details")).toBeVisible();
  expect(session.net).toHaveBeenCalledWith({
    method: "POST",
    path: "/v1/attempts/att_private/runs",
    body: { item_id: "q0", source: "mine", language: "python", stdin: "custom" },
  });
  expect(button(en.code.run)).toBeDisabled();
  expect(button(en.code.runCustom)).toBeDisabled();
  fireEvent.change(box, { target: { value: "next revision" } });
  expect(screen.queryByText("wanted")).toBeNull();
});

it.each([
  [503, "code_runs_off", "off"],
  [503, "unavailable", "unavailable"],
  [429, "rate_limited", "throttled"],
  [429, "run_limit_exceeded", "limit"],
] as const)("identifies the actual cause of a %s %s", async (status, code, label) => {
  session.net.mockResolvedValue({ status, json: { code } });
  render(editor());
  fireEvent.click(button(en.code.run));
  expect(await screen.findByText(en.code[label])).toBeVisible();
  if (code === "run_limit_exceeded") expect(button(en.code.run)).toBeDisabled();
  else expect(button(en.code.run)).toBeEnabled();
});

it.each([false, true])("describes runner availability without a false clock promise (%s)", (off) => {
  session.sandboxUp = false;
  session.runsOff = off;
  render(editor());
  expect(button(en.code.run)).toBeDisabled();
  expect(screen.getByText(off ? en.code.off : en.code.unavailable)).toBeVisible();
  expect(screen.queryByText(/clock is stopped/)).toBeNull();
});

it("rechecks a queued result without consuming a second execution", async () => {
  session.attempt.run_limit = 1;
  session.net
    .mockResolvedValueOnce({ status: 202, json: { id: "run_private", status: "queued" } })
    .mockResolvedValueOnce({ status: 429, json: { code: "rate_limited" } })
    .mockResolvedValueOnce({
      status: 200,
      json: { status: "done", verdict: "CE", compile_output: "Missing value", error: "Compile failed" },
    });
  render(editor());
  fireEvent.click(button(en.code.run));
  fireEvent.click(await screen.findByRole("button", { name: en.code.checkRun }, { timeout: 2000 }));
  expect(await screen.findByText("Missing value", {}, { timeout: 2000 })).toBeVisible();
  expect(session.net.mock.calls.map(([r]) => r.method)).toEqual(["POST", "GET", "GET"]);
  expect(screen.queryByRole("button", { name: en.code.checkRun })).toBeNull();
});

it("discards an earlier output after editing the source while awaiting the runner", async () => {
  let answer!: (v: unknown) => void;
  session.net
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          answer = resolve;
        }),
    )
    .mockRejectedValueOnce(new Error("offline"));
  render(editor());
  fireEvent.click(button(en.code.run));
  fireEvent.change(screen.getByRole("textbox", { name: en.code.editor }), { target: { value: "new source" } });
  answer({ status: 200, json: { status: "done", compile_output: "old error" } });
  fireEvent.click(button(en.code.run));
  await screen.findByText(en.code.unavailable);
  expect(screen.queryByText("old error")).toBeNull();
});

function browserReady() {
  const old = Object.getOwnPropertyDescriptor(navigator, "serviceWorker");
  Object.defineProperty(navigator, "serviceWorker", { configurable: true, value: {} });
  return () => {
    if (old) Object.defineProperty(navigator, "serviceWorker", old);
    else Reflect.deleteProperty(navigator, "serviceWorker");
  };
}
it("holds the device check until storage is confirmed, including a retry when unavailable", async () => {
  const restore = browserReady();
  try {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false }));
    const storage = vi.spyOn(Storage.prototype, "setItem").mockImplementationOnce(() => {
      throw new Error("unavailable");
    });
    render(page(<CheckScreen attemptId={id} />));
    expect(screen.queryByRole("link", { name: en.check.proceed })).toBeNull();
    await screen.findByText(en.check.noResponse);
    expect(button(en.check.proceed)).toBeDisabled();
    storage.mockRestore();
    fireEvent.click(button(en.check.again));
    expect(await screen.findByRole("link", { name: en.check.proceed })).toHaveAttribute("href", "/a/att_private/rules");
    expect(screen.getByText(en.check.noResponse)).toBeVisible();
  } finally {
    restore();
  }
});

it("warns mobile coders, checks the stream once, and recommends low data for a slow device", async () => {
  const restore = browserReady();
  try {
    const close = vi.fn();
    vi.stubGlobal("innerWidth", 375);
    vi.stubGlobal(
      "EventSource",
      class {
        onopen?: () => void;
        close = close;
        constructor() {
          queueMicrotask(() => this.onopen?.());
        }
      },
    );
    let time = 0;
    vi.spyOn(performance, "now").mockImplementation(() => time);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        time += 1100;
        return { ok: true };
      }),
    );
    session.attempt.sections[0]!.coding = true;
    render(page(<CheckScreen attemptId={id} />));
    await screen.findByText(en.check.widthMobile);
    expect(close).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("checkbox"));
    expect(session.setLowBandwidth).toHaveBeenCalledWith(true);
  } finally {
    restore();
  }
});

it("keeps accommodations private, lets a failed request be corrected and requires agreement", async () => {
  vi.mocked(requestAccommodation).mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  render(page(<RulesScreen attemptId={id} />));
  expect(button(en.rules.begin)).toBeDisabled();
  fireEvent.click(screen.getByText(en.rules.accommodation));
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "breaks" } });
  fireEvent.click(button(en.rules.accSend));
  await screen.findByText(en.rules.accFailed);
  await waitFor(() => expect(button(en.rules.accSend)).toBeEnabled());
  fireEvent.click(button(en.rules.accSend));
  await screen.findByText(en.rules.accSent);
  expect(screen.getByRole("combobox")).toBeDisabled();
  expect(requestAccommodation).toHaveBeenCalledWith(id, "breaks");
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(button(en.rules.begin));
  expect(router.push).toHaveBeenCalledWith("/a/att_private/s/0/q/0");
});

it("displays a resume note after the first answer without offering a late request", () => {
  session.attempt.answered = 1;
  session.attempt.sections[0]!.minutes = null;
  session.attempt.tools.calculator = true;
  render(page(<RulesScreen attemptId={id} />, "fa"));
  expect(screen.getByText(fa.rules.resumeNote)).toBeVisible();
  expect(screen.queryByText(fa.rules.accommodation)).toBeNull();
});

it.each(["offline", "queued", "rejected", "saved", "locked"] as const)(
  "announces %s state and keeps the countdown visible before completion",
  (status) => {
    session.sync = { status, pending: 2 };
    session.rtt = 900;
    session.offline = status === "offline";
    render(page(<ExamChrome title="Customer support" />));
    expect(screen.getByLabelText(en.exam.timeLeft)).toBeVisible();
    expect(screen.getByText(en.exam.save[status].replace("{n}", "2"))).toBeVisible();
    fireEvent.click(button(en.exam.turnOn));
    expect(session.setLowBandwidth).toHaveBeenCalledWith(true);
  },
);

it("hides the timer on the receipt and never queries an employer-only result", () => {
  router.path = "/a/att_private/done";
  session.lowBandwidth = true;
  session.sync.pending = 1;
  render(
    page(
      <>
        <ExamChrome title="Customer support" />
        <DoneScreen attemptId={id} mode="employer" webUrl="https://example.test" />
      </>,
    ),
  );
  expect(screen.queryByLabelText(en.exam.timeLeft)).toBeNull();
  expect(screen.getByText(en.done.employerNote)).toBeVisible();
  expect(session.net).not.toHaveBeenCalled();
  expect(screen.queryByText(/Sign out of/)).toBeNull();
});

it.each(["scored", "submitted", "scored_provisional"])(
  "keeps a %s attempt read-only if Back restores an earlier question",
  (status) => {
    session.attempt.status = status;
    router.path = "/a/att_private/s/0/q/0";
    const row = (
      <ExamPages>
        <button>Next question</button>
      </ExamPages>
    );
    const view = render(page(row));
    expect(screen.queryByText("Next question")).toBeNull();
    expect(screen.getByRole("link", { name: en.done.viewReceipt })).toHaveAttribute("href", "/a/att_private/done");
    router.path = "/a/att_private/done";
    view.rerender(page(<ExamPages>Confirmed receipt</ExamPages>));
    expect(screen.getByText("Confirmed receipt")).toBeVisible();
  },
);

it.each([true, false])(
  "protects a provisional result and shows a final result only when ready (%s)",
  async (provisional) => {
    session.net.mockResolvedValue({ status: 200, json: { status: "scored", scaled: 72.8, provisional } });
    render(page(<DoneScreen attemptId={id} mode="practice" webUrl="https://example.test" />));
    if (provisional) {
      await screen.findByText(en.done.provisional);
      expect(screen.queryByText(/Score:/)).toBeNull();
    } else await screen.findByText("Score: 73");
    expect(screen.getByRole("link", { name: en.done.toResults })).toHaveAttribute(
      "href",
      "https://example.test/en/me/attempts/att_private",
    );
    expect(screen.queryByText(/^Submitted:/)).toBeNull();
  },
);

it("renders the server submission instant and keeps the Persian return path", async () => {
  session.net.mockResolvedValue({ status: 200, json: { status: "scored", scaled: 85 } });
  const submittedAt = "2026-01-12T12:34:56Z";
  render(
    page(<DoneScreen attemptId={id} mode="practice" webUrl="https://example.test/" submittedAt={submittedAt} />, "fa"),
  );
  const link = screen.getByRole("link", { name: fa.done.toResults });
  expect(link).toHaveAttribute("href", "https://example.test/me/attempts/att_private");
  expect(link).toHaveAttribute("rel", "noreferrer");
  expect(document.querySelector("time")).toHaveAttribute("datetime", submittedAt);
  await waitFor(() => expect(session.net).toHaveBeenCalledOnce());
});
