import { describe, expect, it } from "vitest";
import { evaluate } from "./calculator";

describe("evaluate", () => {
  it("does arithmetic with precedence and parentheses", () => {
    expect(evaluate("2+3*4")).toBe(14);
    expect(evaluate("(2+3)*4")).toBe(20);
    expect(evaluate("1200 × 12 ÷ 4")).toBe(3600);
  });
  it("reads Persian digits and the Persian decimal mark", () => {
    expect(evaluate("۱۲+۳٫۵")).toBe(15.5);
  });
  it("refuses anything that is not arithmetic", () => {
    expect(evaluate("alert(1)")).toBeNull();
    expect(evaluate("2+")).toBeNull();
    expect(evaluate("1/0")).toBeNull();
  });
});
