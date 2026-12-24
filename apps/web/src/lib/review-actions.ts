"use server";

import { getLocale } from "next-intl/server";
import type { ActionResult } from "./action-result";
import { idempotency, settle, text } from "./actions";
import { call } from "./call";
import { latin } from "./form";

export async function claimTask(form: FormData): Promise<ActionResult> {
  return settle(await call("POST", `/v1/review-tasks/${text(form, "id")}/claim`, { body: {} }));
}

export async function releaseTask(form: FormData): Promise<ActionResult> {
  return settle(await call("POST", `/v1/review-tasks/${text(form, "id")}/release`, { body: {} }));
}

export async function gradeEssay(form: FormData): Promise<ActionResult> {
  const criteria: { id: string; score: number }[] = [];
  for (const [key, value] of form) {
    if (!key.startsWith("score_") || typeof value !== "string" || !value.trim()) continue;
    const raw = value.trim();
    const score = Number(latin(raw).replace("٫", "."));
    if (!/^[0-9۰-۹٠-٩]*[.٫]?[0-9۰-۹٠-٩]+$/.test(raw) || !Number.isFinite(score) || score > 100) {
      const title =
        (await getLocale()) === "en" ? "Check the score for each criterion." : "امتیاز هر معیار را بررسی کنید.";
      return { ok: false, error: { status: 422, title, fields: { [key]: title } } };
    }
    criteria.push({ id: key.slice(6), score });
  }
  return settle(
    await call("POST", `/v1/attempts/${text(form, "attempt_id")}/grades`, {
      headers: idempotency(form),
      body: {
        item_id: text(form, "item_id"),
        criteria,
        reason: text(form, "reason") ?? null,
        confirm: form.get("confirm") === "on",
      },
    }),
  );
}

export async function decideIntegrity(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/integrity-reports/${text(form, "attempt_id")}/decisions`, {
      headers: idempotency(form),
      body: { decision: text(form, "decision"), reason: text(form, "reason") ?? "" },
    }),
  );
}

export async function decideAppeal(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/appeals/${text(form, "appeal_id")}/decisions`, {
      headers: idempotency(form),
      body: { outcome: text(form, "outcome"), reason: text(form, "reason") ?? "" },
    }),
  );
}
