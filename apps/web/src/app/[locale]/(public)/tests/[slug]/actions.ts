"use server";

import type { ActionResult } from "@/lib/action-result";
import { flag, idempotency, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";
import { env } from "@/lib/env";
import { startAttempt } from "@/lib/start";

export async function startPractice(form: FormData): Promise<ActionResult<{ url: string }>> {
  return startAttempt(
    "/v1/practice-attempts",
    {
      test: text(form, "slug"),
      simulate_exam: flag(form, "simulate"),
      feedback_mode: text(form, "feedback_mode") ?? null,
      locale: text(form, "locale") === "en" ? "en" : "fa",
    },
    form,
  );
}

export async function startBadgeExam(form: FormData): Promise<ActionResult<{ url: string }>> {
  return startAttempt(
    `/v1/badge-exams/${text(form, "test_id")}/attempts`,
    { locale: text(form, "locale") === "en" ? "en" : "fa" },
    form,
  );
}

export async function checkoutExam(form: FormData): Promise<ActionResult<{ url?: string; message?: string }>> {
  const result = await call<{ status?: string; url?: string; message?: string }>(
    "POST",
    `/v1/badge-exams/${text(form, "test_id")}/checkout`,
    { body: {}, headers: idempotency(form) },
  );
  const settled = await settle(result);
  if (!settled.ok) return settled;
  return {
    ok: true,
    data: { url: result.data?.url, message: result.data?.status === "unavailable" ? result.data.message : undefined },
  };
}

/** Development only: a stand-in for the payment, so a badge exam can be taken on a laptop. */
export async function grantDevCredit(form: FormData): Promise<ActionResult> {
  if (!env().DEV_TOOLS) return { ok: false, error: { status: 404, title: "Not found" } };
  return settle(
    await call("POST", "/v1/dev/exam-credits", {
      body: { test_id: text(form, "test_id") },
      headers: idempotency(form),
    }),
  );
}
