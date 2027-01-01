"use server";

import { getLocale } from "next-intl/server";
import type { ActionResult } from "@/lib/action-result";
import { ifMatch } from "@/lib/api/server";
import { flag, idempotency, int, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";
import { startAttempt } from "@/lib/start";
import { timingError, timingValue } from "../timing";

const id = (form: FormData) => {
  const value = text(form, "id");
  if (!value || !/^[A-Za-z0-9_-]+$/.test(value)) throw new Error("Invalid record");
  return value;
};

export async function saveSettings(form: FormData): Promise<ActionResult> {
  const days = timingValue("deadline_days", form.get("deadline_days") ?? "7");
  if (days == null) return timingError("deadline_days", await getLocale());
  const before = timingValue("before_deadline_hours", form.get("before_deadline_hours") ?? "24");
  if (before == null) return timingError("before_deadline_hours", await getLocale());
  const after = timingValue("after_invite_hours", form.get("after_invite_hours"));
  if (after === undefined) return timingError("after_invite_hours", await getLocale());
  return settle(
    await call("PATCH", `/v1/assessments/${id(form)}`, {
      headers: ifMatch(int(form, "version") ?? 1),
      body: {
        settings: {
          deadline_days: days,
          ...(!flag(form, "locked") && {
            randomize: flag(form, "randomize"),
            accept_badges: flag(form, "accept_badges") ? ["*"] : [],
          }),
          reminders: {
            before_deadline_hours: before,
            after_invite_hours: after,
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
  const limit = timingValue("max_attempts", form.get("max_attempts"));
  if (limit === undefined) return timingError("max_attempts", await getLocale());
  return settle(
    await call("POST", `/v1/assessments/${id(form)}/public-links`, {
      headers: idempotency(form),
      body: {
        max_attempts: limit,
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
