"use server";

import type { ActionResult } from "@/lib/action-result";
import { idempotency, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";
import { launchUrl } from "@/lib/locale";
import type { Started } from "@/lib/start";

/** Continue an attempt in the player from here: a one-time code, redeemed at once by a fresh device id. */
export async function continueAttempt(form: FormData): Promise<ActionResult<{ url: string }>> {
  const id = text(form, "attempt_id") ?? "";
  const code = await call<{ code: string }>("POST", `/v1/attempts/${id}/resume-codes`, { headers: idempotency(form) });
  if (!code.data) return settle(code) as Promise<ActionResult<{ url: string }>>;
  const device = crypto.randomUUID();
  const result = await call<Started>("POST", "/v1/attempts/resume", {
    body: { attempt_id: id, code: code.data.code },
    headers: { "X-Tavan-Device": device },
  });
  const settled = await settle(result);
  if (!settled.ok || !result.data) return settled as ActionResult<{ url: string }>;
  return { ok: true, data: { url: launchUrl(result.data, device) } };
}

export async function sendStatement(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/integrity-reports/${text(form, "attempt_id")}/candidate-statements`, {
      body: { text: text(form, "text") ?? "" },
      headers: idempotency(form),
    }),
  );
}

export async function fileAppeal(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/attempts/${text(form, "attempt_id")}/appeals`, {
      body: { kind: text(form, "kind") ?? "grade", statement: text(form, "statement") ?? "" },
      headers: idempotency(form),
    }),
  );
}
