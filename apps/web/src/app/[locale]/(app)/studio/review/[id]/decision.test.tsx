import { fireEvent, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { renderUI } from "@/test/intl";
import { signQuestion } from "../../actions";
import { PanelSheet, SignQuestion } from "./decision";

vi.mock("../../actions", () => ({
  signQuestion: vi.fn(async () => ({ ok: true })),
  saveCutScore: vi.fn(async () => ({ ok: true })),
}));

for (const locale of ["fa", "en"] as const) {
  const fa = locale === "fa";

  it("requires fresh confirmation on every decision change in " + locale, async () => {
    vi.mocked(signQuestion).mockClear();
    renderUI(<SignQuestion id="tst_1" item="item_1" pool="practice" version={3} revision={2} fa={fa} />, locale);
    const choice = screen.getByRole("combobox");
    const confirm = screen.getByRole("checkbox");
    const save = screen.getByRole("button", { name: fa ? "ثبت نظر نهایی" : "Record final decision" });
    expect(save).toBeDisabled();
    expect(confirm).toBeDisabled();
    fireEvent.change(choice, { target: { value: "approve" } });
    expect(save).toBeDisabled();
    fireEvent.click(confirm);
    expect(save).toBeEnabled();
    fireEvent.change(choice, { target: { value: "wording" } });
    expect(confirm).not.toBeChecked();
    expect(save).toBeDisabled();
    expect(signQuestion).not.toHaveBeenCalled();
    fireEvent.click(confirm);
    fireEvent.click(save);
    await waitFor(() => expect(signQuestion).toHaveBeenCalledTimes(1));
    const form = vi.mocked(signQuestion).mock.calls[0]![0];
    expect(Object.fromEntries(form.entries())).toMatchObject({
      id: "tst_1",
      item: "item_1",
      pool: "practice",
      version: "3",
      revision: "2",
      decision: "wording",
      confirmed: "on",
    });
  });

  it("starts with a blank panel and resets confirmation on edits in " + locale, () => {
    renderUI(<PanelSheet id="tst_1" version={3} versions={{ item_1: 2 }} fa={fa} />, locale);
    const field = screen.getByRole("textbox");
    const submit = screen.getByRole("button");
    expect(field).toHaveValue("");
    expect(submit).toBeDisabled();
    fireEvent.change(field, { target: { value: "[]" } });
    expect(screen.getByRole("checkbox")).toBeDisabled();
    const draft = {
      expected_version: 3,
      question_versions: { item_1: 2 },
      panel: Array.from({ length: 5 }, (_, i) => ({ expert_id: "fixture_" + i, ratings: { item_1: 0.6 } })),
    };
    fireEvent.change(field, { target: { value: JSON.stringify({ test_id: "tst_1", draft }) } });
    fireEvent.click(screen.getByRole("checkbox"));
    expect(submit).toBeEnabled();
    fireEvent.change(field, { target: { value: "[{}]" } });
    expect(submit).toBeDisabled();
  });
}
