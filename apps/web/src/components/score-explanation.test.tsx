import { cleanup, render, screen } from "@testing-library/react";
import { createTranslator } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import type { AttemptResult } from "@/lib/types";
import { ScoreExplanation } from "./score-explanation";

let locale: "en" | "fa" = "en";
vi.mock("next-intl/server", () => ({
  getLocale: async () => locale,
  getTranslations: async () =>
    createTranslator({
      locale,
      messages: locale === "en" ? en : fa,
      namespace: "attempt",
    }),
}));
afterEach(() => {
  locale = "en";
  cleanup();
});

async function show(result: AttemptResult) {
  render(await ScoreExplanation({ result, counts: { answered: 4, total_items: 7 } }));
}

it("distinguishes a proposed threshold from a calibrated score and names unanswered items", async () => {
  await show({
    status: "scored",
    calibrated: true,
    scaled: 79,
    passed: true,
    cut_basis: "start",
    cut_note_en: "Unreviewed",
  });
  expect(screen.getByText("4 of 7 answered · 3 unanswered")).toBeVisible();
  expect(screen.getByText(en.attempt.calibratedRule)).toBeVisible();
  expect(screen.getByText(en.attempt.startingCut)).toBeVisible();
  expect(screen.queryByText(en.attempt.expertCut)).toBeNull();
});

it("shows a panel threshold for the judged version in Persian", async () => {
  locale = "fa";
  await show({
    status: "scored",
    calibrated: false,
    scaled: 72,
    passed: false,
    cut_basis: "panel",
    cut_note_fa: "نظر پنل",
  });
  expect(screen.getByText(fa.attempt.weightedRule)).toBeVisible();
  expect(screen.getByText(fa.attempt.expertCut)).toBeVisible();
  expect(screen.getByText("نظر پنل")).toBeVisible();
});

it("withholds final guidance during manual review", async () => {
  await show({
    status: "provisional",
    human_review_pending: true,
    passed: true,
    cut_basis: "panel",
    calibrated: false,
    scaled: 87,
  });
  expect(screen.getByText(en.attempt.provisionalTitle)).toBeVisible();
  expect(screen.queryByText(en.attempt.expertCut)).toBeNull();
  expect(screen.queryByText(en.attempt.weightedRule)).toBeNull();
});

it("respects level-only feedback", async () => {
  await show({ status: "scored", level: "solid", calibrated: true });
  expect(screen.getByText(en.attempt.levelOnly)).toBeVisible();
  expect(screen.queryByText(en.attempt.calibratedRule)).toBeNull();
});

it("shows available practice counts and the automatic marking rule", async () => {
  render(await ScoreExplanation({ result: { status: "scored", practice: { answered: 0, total: 5, items: [] } } }));
  expect(screen.getByText("0 of 5 answered · 5 unanswered")).toBeVisible();
  expect(screen.getByText(en.attempt.practiceRule)).toBeVisible();
});
