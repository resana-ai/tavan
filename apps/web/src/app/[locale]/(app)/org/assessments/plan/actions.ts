"use server";
import { idempotency, list, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";
import type { ActionResult } from "@/lib/action-result";
import { getMe } from "@/lib/session";

export async function saveDraft(form: FormData): Promise<ActionResult<{ id: string }>> {
  const me = await getMe();
  const fa = text(form, "locale") !== "en";
  if (!me?.org_id || me.org_id !== text(form, "org_id") || !me.can.recruiter)
    return {
      ok: false,
      error: {
        status: 403,
        title: fa ? "سازمان فعال را بررسی و صفحه را تازه کنید." : "Check the current workspace and refresh.",
      },
    };
  const ids = list(form, "test_ids");
  const versions = list(form, "versions").map(Number);
  const minutes = Number(text(form, "minutes"));
  const title = text(form, "title") ?? "";
  if (
    title.length < 3 ||
    title.length > 200 ||
    !ids.length ||
    ids.length > 10 ||
    new Set(ids).size !== ids.length ||
    versions.length !== ids.length ||
    versions.some((v) => !Number.isInteger(v) || v < 1) ||
    !Number.isInteger(minutes) ||
    minutes < 5 ||
    minutes > 180
  )
    return {
      ok: false,
      error: {
        status: 422,
        title: fa ? "نام، نسخه‌ها و زمان طرح را بررسی کنید." : "Review the plan name, versions and duration.",
      },
    };
  const result = await call<{ id: string }>("POST", "/v1/assessments", {
    headers: idempotency(form),
    body: {
      title,
      test_ids: ids,
      max_minutes: minutes,
      publish: false,
      reviewed_versions: Object.fromEntries(ids.map((id, i) => [id, versions[i]])),
    },
  });
  const saved = await settle(result);
  return saved.ok ? { ok: true, data: { id: result.data?.id ?? "" } } : saved;
}
