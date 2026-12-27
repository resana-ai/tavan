import { describe, expect, it } from "vitest";
import { flag, int, latin, list, rials, text } from "./form";

function form(entries: Record<string, string | string[]>): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries))
    for (const v of Array.isArray(value) ? value : [value]) data.append(key, v);
  return data;
}

describe("form reading", () => {
  it("reads Persian digits and separators and converts toman to rials", () => {
    expect(latin("۱٬۲۵۰")).toBe("1250");
    expect(int(form({ n: "۱٬۲۵۰" }), "n")).toBe(1250);
    expect(rials(form({ p: "۱۵۰٬۰۰۰" }), "p")).toBe(1_500_000);
    expect(int(form({ n: "x" }), "n")).toBeUndefined();
  });
  it("trims text, reads switches and lists", () => {
    expect(text(form({ t: "  سلام  " }), "t")).toBe("سلام");
    expect(text(form({ t: "   " }), "t")).toBeUndefined();
    expect(flag(form({ f: "on" }), "f")).toBe(true);
    expect(flag(form({}), "f")).toBe(false);
    expect(list(form({ a: ["x", "", "y"] }), "a")).toEqual(["x", "y"]);
  });
});
