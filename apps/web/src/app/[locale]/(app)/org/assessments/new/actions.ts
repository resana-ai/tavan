"use server";

import type { ActionResult } from "@/lib/action-result";
import { flag, idempotency, int, list, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";

export async function createAssessment(form: FormData): Promise<ActionResult<{ id: string }>> {
  const template = text(form, "role_template_id");
  const tests = list(form, "test_ids");
  const result = await call<{ id: string }>("POST", "/v1/assessments", {
    headers: idempotency(form),
    body: {
      title: text(form, "title") ?? "",
      role_template_id: template ?? null,
      test_ids: tests.length ? tests : null,
      max_minutes: int(form, "max_minutes") ?? null,
      ai_policy: text(form, "ai_policy") ?? "not_allowed",
      publish: flag(form, "publish"),
    },
  });
  const settled = await settle(result);
  return settled.ok ? { ok: true, data: { id: result.data?.id ?? "" }, message: settled.message } : settled;
}

export async function suggestFromJob(form: FormData): Promise<ActionResult<{ test_ids: string[] }>> {
  const result = await call<{
    test_ids?: string[];
    components?: { test_id?: string }[];
    suggestions?: { test_id?: string }[];
  }>("POST", "/v1/assessments/from-job", {
    body: { text: text(form, "job_text") ?? "", locale: text(form, "locale") === "en" ? "en" : "fa" },
    headers: idempotency(form),
  });
  const settled = await settle(result);
  if (!settled.ok) return settled;
  const d = result.data ?? {};
  const ids =
    d.test_ids ?? (d.components ?? d.suggestions ?? []).map((c) => c.test_id).filter((x): x is string => Boolean(x));
  return { ok: true, data: { test_ids: ids } };
}
