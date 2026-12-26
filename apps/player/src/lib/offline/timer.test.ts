import { describe, expect, it } from "vitest";
import { clock, creditLeft, crossedWarning, remainingNow } from "./timer";

const base = { remaining: 1800, receivedAt: 1_000_000, credit: 600, offlineSince: null as number | null };

describe("remainingNow", () => {
  it("counts down while online", () => {
    expect(remainingNow(base, 1_000_000 + 60_000)).toBe(1740);
  });
  it("stands still during an outage within the credit", () => {
    const dropped = { ...base, offlineSince: 1_000_000 + 60_000 };
    expect(remainingNow(dropped, 1_000_000 + 60_000 + 300_000)).toBe(1740);
  });
  it("runs again once the credit is used up", () => {
    const dropped = { ...base, offlineSince: 1_000_000 + 60_000 };
    expect(remainingNow(dropped, 1_000_000 + 60_000 + 700_000)).toBe(1640);
  });
  it("is untimed when the attempt has no deadline", () => {
    expect(remainingNow({ ...base, remaining: null }, 5)).toBeNull();
  });
  it("holds still while the sandbox pause lasts", () => {
    expect(remainingNow({ ...base, paused: true }, 1_000_000 + 999_000)).toBe(1800);
  });
  it("never goes below zero", () => {
    expect(remainingNow(base, 1_000_000 + 99_999_000)).toBe(0);
  });
});

describe("helpers", () => {
  it("shows the credit left", () => {
    expect(creditLeft({ ...base, offlineSince: 1_000_000 }, 1_000_000 + 120_000)).toBe(480);
  });
  it("formats the clock", () => {
    expect(clock(3909)).toBe("1:05:09");
    expect(clock(309)).toBe("05:09");
  });
  it("warns once at 10 and 2 minutes", () => {
    expect(crossedWarning(601, 600)).toBe(600);
    expect(crossedWarning(121, 120)).toBe(120);
    expect(crossedWarning(500, 499)).toBeNull();
  });
});
