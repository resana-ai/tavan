"use server";

import type { ActionResult } from "@/lib/action-result";
import { ifMatch } from "@/lib/api/server";
import { flag, idempotency, int, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";
import { startAttempt } from "@/lib/start";

const id = (form: FormData) => {
  const value = text(form, "id");
  if (!value || !/^[A-Za-z0-9_-]+$/.test(value)) throw new Error("Invalid record");
  return value;
};

export async function saveSettings(form: FormData): Promise<ActionResult> {
  const before = int(form, "after_invite_hours");
  return settle(
    await call("PATCH", `/v1/assessments/${id(form)}`, {
      headers: ifMatch(int(form, "version") ?? 1),
      body: {
        settings: {
          deadline_days: int(form, "deadline_days") ?? 7,
          ...(!flag(form, "locked") && {
            randomize: flag(form, "randomize"),
            accept_badges: flag(form, "accept_badges") ? ["*"] : [],
          }),
          reminders: {
            before_deadline_hours: int(form, "before_deadline_hours") ?? 24,
            after_invite_hours: before ?? null,
          },
        },
      },
    }),
  );
}

export async function publishAssessment(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/assessments/${id(form)}/publish`, {
      headers: { ...idempotency(form), "X-Tavan-Review": text(form, "reviewKey") ?? "" },
      body: {},
    }),
  );
}

export async function archiveAssessment(form: FormData): Promise<ActionResult> {
  return settle(await call("POST", `/v1/assessments/${id(form)}/archive`, { headers: idempotency(form), body: {} }));
}

export async function duplicateAssessment(form: FormData): Promise<ActionResult<{ id: string }>> {
  const result = await call<{ id: string }>("POST", `/v1/assessments/${id(form)}/duplicate`, {
    headers: idempotency(form),
    body: {},
  });
  const settled = await settle(result);
  return settled.ok ? { ok: true, data: { id: result.data?.id ?? "" } } : settled;
}

export async function previewAssessment(form: FormData): Promise<ActionResult<{ url: string }>> {
  return startAttempt(
    `/v1/assessments/${id(form)}/preview-attempts`,
    { locale: text(form, "locale") === "en" ? "en" : "fa" },
    form,
  );
}

export async function createLink(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/assessments/${id(form)}/public-links`, {
      headers: idempotency(form),
      body: {
        max_attempts: int(form, "max_attempts") ?? null,
        label: text(form, "label") ?? null,
        require_otp: flag(form, "require_otp"),
      },
    }),
  );
}

export async function closeLink(form: FormData): Promise<ActionResult> {
  return settle(await call("DELETE", `/v1/public-links/${id(form)}`));
}

export async function invitationAction(form: FormData): Promise<ActionResult> {
  const action = text(form, "action");
  if (action !== "resend" && action !== "extend" && action !== "cancel") {
    return { ok: false, error: { status: 422, title: "Invalid action" } };
  }
  const path = `/v1/invitations/${id(form)}/${action}`;
  return settle(await call("POST", path, { headers: idempotency(form), body: action === "extend" ? { days: 3 } : {} }));
}

export async function decideExtension(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/extension-requests/${id(form)}/decision`, { body: { approve: flag(form, "approve") } }),
  );
}
