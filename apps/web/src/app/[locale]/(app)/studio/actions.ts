"use server";

import type { ActionResult } from "@/lib/action-result";
import { flag, idempotency, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";
import { panelPacket } from "./panel-packet";

export async function saveCutScore(form: FormData): Promise<ActionResult> {
  const id = text(form, "id");
  if (!id || !/^[\w-]{1,40}$/.test(id)) return { ok: false, error: { status: 422, title: "ID" } };
  let versions: unknown;
  try {
    versions = JSON.parse(text(form, "versions") ?? "{}");
  } catch {
    return { ok: false, error: { status: 422, title: "JSON", fields: { panel: "JSON" } } };
  }
  const body = panelPacket(text(form, "panel") ?? "", id, Number(text(form, "version")), versions);
  if (!body || !flag(form, "confirmed")) {
    const title =
      form.get("locale") === "fa"
        ? "نسخه‌ها و تأیید نهایی را بررسی کنید."
        : "Check the versions and final confirmation.";
    return { ok: false, error: { status: 422, title, fields: { panel: title } } };
  }
  return settle(
    await call("POST", `/v1/ops/tests/${id}/cut-scores`, {
      body,
      headers: idempotency(form),
    }),
  );
}

export async function signQuestion(form: FormData): Promise<ActionResult> {
  const id = text(form, "id");
  if (!id || !/^[\w-]{1,40}$/.test(id)) return { ok: false, error: { status: 422, title: "ID" } };
  return settle(
    await call("POST", `/v1/ops/tests/${id}/review`, {
      body: {
        expected_version: Number(text(form, "version")),
        item_id: text(form, "item"),
        item_version: Number(text(form, "revision")),
        pool: text(form, "pool"),
        decision: text(form, "decision"),
        confirmed: flag(form, "confirmed"),
      },
      headers: idempotency(form),
    }),
  );
}

export async function applyCalibration(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/ops/calibration/${text(form, "id")}/apply`, {
      body: { action: text(form, "action") ?? "apply" },
      headers: idempotency(form),
    }),
  );
}
