"use server";

import type { ActionResult } from "@/lib/action-result";
import { settle, text } from "@/lib/actions";
import { call } from "@/lib/call";

export async function compareAttempts(form: FormData): Promise<ActionResult<unknown>> {
  return settle(
    await call("POST", `/v1/assessments/${text(form, "assessment") ?? ""}/comparisons`, {
      body: { attempt_ids: form.getAll("attempt_id") },
    }),
  );
}
