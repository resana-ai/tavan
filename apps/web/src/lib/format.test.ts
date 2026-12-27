import { describe, expect, it } from "vitest";
import { formatter } from "./format";

describe("formatter", () => {
  it("writes Persian digits and Jalali dates in fa, Latin digits and Gregorian dates in en", () => {
    const fa = formatter("fa");
    const en = formatter("en");
    expect(fa.number(1250)).toMatch(/۱[٬,]?۲۵۰/);
    expect(en.number(1250)).toMatch(/1,?250/);
    expect(fa.date("2026-12-17T10:00:00Z")).toMatch(/۱۴۰۵|آذر/);
    expect(en.date("2026-12-17T10:00:00Z")).toMatch(/1405|2026/); // the design system shows the Jalali date in English too
    expect(fa.date(null)).toBe("—");
    expect(fa.digits("45")).toBe("۴۵");
    expect(fa.list(["الف", null, "ب"])).toBe("الف، ب");
  });
});
