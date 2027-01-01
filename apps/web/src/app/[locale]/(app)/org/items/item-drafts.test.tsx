import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { renderUI } from "@/test/intl";
import { createItem } from "./actions";
import { ItemForm } from "./item-forms";

vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));
vi.mock("./actions", () => ({ createItem: vi.fn() }));
const save = vi.mocked(createItem);

function field(name: string) {
  return document.querySelector<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>('[name="' + name + '"]')!;
}
function enter(name: string, value: string) {
  fireEvent.change(field(name), { target: { value } });
}
beforeEach(() => {
  save.mockReset();
});

it.each(["fa", "en"] as const)("preserves each answer draft across question types in %s", (locale) => {
  renderUI(<ItemForm />, locale);
  enter("body_md", "پایتخت ایران چیست؟");
  enter("options", "*تهران\nکرمان");
  enter("type", "mcq_multi");
  expect(field("options")).toHaveValue("*تهران\nکرمان");
  enter("type", "essay");
  expect(field("options")).toHaveValue("");
  enter("options", "Explanation|۲");
  enter("type", "numeric");
  enter("key", "۲٫۵");
  enter("type", "short");
  expect(field("key")).toHaveValue("");
  enter("key", "تهران | Tehran");
  enter("type", "numeric");
  expect(field("key")).toHaveValue("۲٫۵");
  enter("type", "essay");
  expect(field("options")).toHaveValue("Explanation|۲");
  enter("type", "short");
  expect(field("key")).toHaveValue("تهران | Tehran");
  enter("key", "");
  enter("type", "mcq_single");
  expect(field("options")).toHaveValue("*تهران\nکرمان");
  enter("type", "short");
  expect(field("key")).toHaveValue("");
  expect(field("body_md")).toHaveValue("پایتخت ایران چیست؟");
});

it("sends only the selected answer, keeps drafts after refusal and clears every answer after saving", async () => {
  renderUI(<ItemForm />, "en");
  enter("body_md", "What is half of five?");
  enter("options", "*2.5\n3");
  enter("type", "numeric");
  enter("key", "2.5");
  save.mockResolvedValueOnce({ ok: false, error: { status: 422, title: "Try again", fields: { key: "Invalid" } } });
  fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
  await screen.findByText("Try again");
  const sent = save.mock.calls[0]![0];
  expect(sent.get("key")).toBe("2.5");
  expect(sent.has("options")).toBe(false);
  expect(field("key")).toHaveValue("2.5");
  enter("type", "mcq_single");
  expect(field("options")).toHaveValue("*2.5\n3");
  enter("type", "numeric");
  save.mockResolvedValueOnce({ ok: true, data: { id: "q1" } });
  fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
  await waitFor(() => expect(field("body_md")).toHaveValue(""));
  enter("type", "mcq_single");
  expect(field("options")).toHaveValue("");
  enter("type", "numeric");
  expect(field("key")).toHaveValue("");
});

it("does not clear an answer being corrected when an earlier draft completes", async () => {
  const pending = Promise.withResolvers<Awaited<ReturnType<typeof createItem>>>();
  save.mockReturnValueOnce(pending.promise);
  renderUI(<ItemForm />, "en");
  enter("body_md", "Capital city?");
  enter("type", "short");
  enter("key", "Tehran");
  const submit = screen.getByRole("button", { name: "Save draft" });
  fireEvent.click(submit);
  await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
  enter("key", "Tehran | تهران");
  pending.resolve({ ok: true, data: { id: "q2" } });
  await waitFor(() => expect(submit).toBeEnabled());
  expect(save.mock.calls[0]![0].get("key")).toBe("Tehran");
  enter("type", "numeric");
  enter("type", "short");
  expect(field("key")).toHaveValue("Tehran | تهران");
  expect(field("body_md")).toHaveValue("Capital city?");
});
