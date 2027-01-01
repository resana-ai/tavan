import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Assessment } from "@/lib/types";
import { metrics, recommend, referenceRows, type Reference, type Test } from "./plan";
import { Planner } from "./planner";
import { saveDraft } from "./actions";
import { suggestFromJob } from "../new/actions";

vi.mock("../new/actions", () => ({ suggestFromJob: vi.fn() }));
vi.mock("./actions", () => ({ saveDraft: vi.fn() }));
vi.mock("@/components/app-link", () => ({
  AppLink: ({ children, href }: { children: ReactNode; href: string }) => <a href={href}>{children}</a>,
}));

const sample = (id: string, skill: string, duration: number): Test => ({
  id,
  skill_id: skill,
  duration_min: duration,
  version: 3,
  level: "basic",
  question_count: 8,
  has_coding: false,
  title_en: id,
  title_fa: id,
  slug: id,
});
const tests = [
  sample("long", "spreadsheet", 48),
  sample("short", "spreadsheet", 25),
  sample("finance", "finance", 25),
  sample("coding", "coding", 10),
];
const reference: Reference = {
  key: "finance",
  kind: "role",
  title: "Accountant",
  skills: ["spreadsheet", "finance", "coding"],
  ids: ["long", "finance", "coding"],
  missing: 0,
};
function open(fa = false) {
  render(<Planner org="workspace-one" fa={fa} tests={tests} references={[reference]} limited={false} />);
}
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const change = (name: string, value: string) => fireEvent.change(screen.getByLabelText(name), { target: { value } });

beforeEach(() => vi.clearAllMocks());

describe("Time and test limits", () => {
  it("finds wider coverage than a greedy template prefix, without repeating a skill", () => {
    const proposal = recommend(tests, reference, 60, 5);
    expect(proposal.map((t) => t.id)).toEqual(["short", "finance", "coding"]);
    expect(metrics(proposal, reference.skills)).toMatchObject({ minutes: 60, questions: 24, gaps: [] });
    expect(recommend(tests, reference, 60, 2).map((t) => t.id)).toEqual(["finance", "coding"]);
    expect(recommend(tests, reference, 120, 3).map((t) => t.id)).toEqual(["long", "finance", "coding"]);
    expect(recommend(tests, reference, 9, 3)).toEqual([]);
    expect(recommend(tests, reference, 181, 4)).toEqual([]);
    expect(recommend(tests, reference, 100, 0)).toEqual([]);
  });
  it("resolves catalogue slugs to skills and flags historical custom and retired tests", () => {
    const past = {
      id: "old",
      title: "Last plan",
      total_minutes: 100,
      components: [
        { kind: "library", test_id: "long", skill_id: "spreadsheet" },
        { kind: "custom" },
        { kind: "library", test_id: "retired", skill_id: "retired-skill" },
      ],
    } as Assessment;
    const rows = referenceRows(
      tests,
      [
        {
          id: "role",
          title_en: "Role",
          title_fa: "نقش",
          skill_ids: ["long"],
          components: [{ test_id: "old-id", slug: "long" }],
        },
      ],
      [past],
      true,
    );
    expect(rows[0]).toMatchObject({ title: "نقش", skills: ["spreadsheet"], ids: ["long"], missing: 0 });
    expect(rows[1]).toMatchObject({
      ids: ["long"],
      missing: 2,
      originalMinutes: 100,
      skills: ["spreadsheet", "retired-skill"],
    });
  });
});

it("prevents overrun, reorders, retries using one key, saves a genuine ordered draft action", async () => {
  vi.mocked(saveDraft)
    .mockRejectedValueOnce(new Error())
    .mockResolvedValueOnce({ ok: true, data: { id: "asm_demo" } });
  open();
  change("New draft title", "Analyst");
  click("Copy reference");
  expect(screen.getByRole("alert").textContent).toContain("23 minutes over");
  expect(screen.getByRole("button", { name: "Save as draft" })).toBeDisabled();
  click("Use suggestion");
  click("Move up finance");
  click("Save as draft");
  await screen.findByText(/Could not confirm/);
  click("Save as draft");
  expect(await screen.findByText(/Draft saved/)).toHaveAttribute("href", "/org/assessments/asm_demo");
  const [first, second] = vi.mocked(saveDraft).mock.calls;
  expect(first![0].getAll("test_ids")).toEqual(["finance", "short", "coding"]);
  expect(first![0].getAll("versions")).toEqual(["3", "3", "3"]);
  expect(first![0].get("_idem")).toBeTruthy();
  expect(second![0].get("_idem")).toEqual(first![0].get("_idem"));
  expect(screen.getByRole("button", { name: "Save as draft" })).toBeDisabled();
});

it("uses explicit job analysis and never forwards ad text when saving", async () => {
  vi.mocked(suggestFromJob).mockResolvedValue({ ok: true, data: { test_ids: ["long", "long", "unknown"] } });
  vi.mocked(saveDraft).mockResolvedValue({ ok: true, data: { id: "asm_short" } });
  open();
  change("Job description", "Test spreadsheets and export reports.");
  expect(suggestFromJob).not.toHaveBeenCalled();
  click("Suggest tests");
  await screen.findByText(/Review the suggested/);
  expect(screen.getByLabelText("Job description")).toHaveValue("");
  expect(screen.getByRole("button", { name: "Copy reference" })).toBeDisabled();
  expect(screen.queryByRole("button", { name: "Remove long" })).toBeNull();
  click("Use suggestion");
  change("New draft title", "Office role");
  click("Save as draft");
  await waitFor(() => expect(saveDraft).toHaveBeenCalledTimes(1));
  const data = vi.mocked(saveDraft).mock.calls[0]![0];
  expect(data.getAll("test_ids")).toEqual(["long"]);
  expect(data.has("job_text")).toBe(false);
});

it("validates the Persian UI and rejects unsuitable imports", async () => {
  open(true);
  change("سقف دقیقه", "2");
  expect(screen.getByRole("alert").textContent).toContain("۱۸۰");
  const brief = "تهیهٔ گزارش‌های ماهانه و تطبیق اسناد مالی";
  change("شرح شغل", brief);
  fireEvent.change(screen.getByLabelText("بارگذاری شرح شغل"), { target: { files: [new File(["x"], "resume.pdf")] } });
  expect(await screen.findByText(/مارک‌داون/)).toBeTruthy();
  expect(screen.getByLabelText("شرح شغل")).toHaveValue(brief);
  expect(suggestFromJob).not.toHaveBeenCalled();
});

it("replaces a typed brief only after successfully reading a usable file", async () => {
  open();
  const original = "Prepare monthly reports and reconcile expenses.";
  change("Job description", original);
  const upload = screen.getByLabelText("Upload brief");
  const description = screen.getByLabelText("Job description");
  function load(read: () => Promise<string>) {
    const file = Object.assign(new File([], "job.md"), { text: read });
    fireEvent.change(upload, { target: { files: [file] } });
  }
  load(async () => {
    throw Error();
  });
  await screen.findByText(/Choose a TXT/);
  expect(description).toHaveValue(original);
  for (const value of ["   ", "unreadable\0text", "a".repeat(20001)]) {
    load(async () => value);
    await waitFor(() => expect(description).toBeEnabled());
    expect(screen.getByText(/Choose a TXT/)).toBeVisible();
    expect(description).toHaveValue(original);
  }
  const updated = "Reconcile customer accounts and prepare invoices.";
  load(async () => updated);
  await waitFor(() => expect(description).toHaveValue(updated));
  expect(screen.queryByText(/Choose a TXT/)).toBeNull();
  expect(suggestFromJob).not.toHaveBeenCalled();
});
