"use server";

import type { ActionResult } from "@/lib/action-result";
import { ifMatch } from "@/lib/api/server";
import { flag, idempotency, int, list, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";

export async function grantRole(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", "/v1/org/member-roles", {
      body: { user_id: text(form, "user_id"), role: text(form, "role") },
      headers: idempotency(form),
    }),
  );
}

export async function revokeRole(form: FormData): Promise<ActionResult> {
  return settle(await call("DELETE", `/v1/org/member-roles/${text(form, "user_id")}/${text(form, "role")}`));
}

export async function saveOrgSettings(form: FormData): Promise<ActionResult> {
  return settle(
    await call("PATCH", "/v1/org/settings", {
      headers: ifMatch(int(form, "version") ?? 1),
      body: {
        default_deadline_days: int(form, "default_deadline_days"),
        retention_months: int(form, "retention_months"),
        essay_review_sla_days: int(form, "essay_review_sla_days"),
        ai_policy_default: text(form, "ai_policy_default"),
        self_review_allowed: flag(form, "self_review_allowed"),
        accept_badges_default: flag(form, "accept_badges_default"),
      },
    }),
  );
}

export async function addWebhook(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", "/v1/webhooks", {
      body: { url: text(form, "url"), events: list(form, "events") },
      headers: idempotency(form),
    }),
  );
}

export async function testWebhook(form: FormData): Promise<ActionResult> {
  return settle(await call("POST", `/v1/webhooks/${text(form, "id")}/test`, { body: {}, headers: idempotency(form) }));
}

export async function deleteWebhook(form: FormData): Promise<ActionResult> {
  return settle(await call("DELETE", `/v1/webhooks/${text(form, "id")}`));
}
