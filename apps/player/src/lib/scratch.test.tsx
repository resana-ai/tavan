import { act, fireEvent, render, screen } from "@testing-library/react";
import { hydrateRoot } from "react-dom/client";
import { renderToString } from "react-dom/server";
import { afterEach, expect, it, vi } from "vitest";
import { useScratch } from "./scratch";

function Pad({ id }: { id: string }) {
  const [text, write] = useScratch(id);
  return <textarea aria-label="pad" value={text} onChange={(e) => write(e.target.value)} />;
}
const pad = () => screen.getByLabelText("pad") as HTMLTextAreaElement;
const type = (value: string) => fireEvent.change(pad(), { target: { value } });

afterEach(() => {
  vi.restoreAllMocks();
  document.body.innerHTML = "";
});

it("keeps the notes of one attempt over the questions, apart from another attempt", () => {
  const first = render(<Pad id="a1" />);
  type("x = 2");
  expect(localStorage.getItem("tavan.scratch.a1")).toBe("x = 2");
  first.unmount();
  const second = render(<Pad id="a1" />);
  expect(pad().value).toBe("x = 2");
  second.rerender(<Pad id="a2" />);
  expect(pad().value).toBe("");
});

it("loses nothing when the browser refuses to store", () => {
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("full");
  });
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("private");
  });
  const view = render(<Pad id="a3" />);
  type("one");
  type("one two");
  view.unmount();
  render(<Pad id="a3" />);
  expect(pad().value).toBe("one two");
});

it("shows saved notes after the server's empty page without a mismatch", async () => {
  localStorage.setItem("tavan.scratch.a4", "saved earlier");
  const host = document.body.appendChild(document.createElement("div"));
  host.innerHTML = renderToString(<Pad id="a4" />);
  expect(pad().value).toBe("");
  const wrong = vi.fn();
  const root = await act(async () => hydrateRoot(host, <Pad id="a4" />, { onRecoverableError: wrong }));
  expect(pad().value).toBe("saved earlier");
  expect(wrong).not.toHaveBeenCalled();
  act(() => root.unmount());
});
