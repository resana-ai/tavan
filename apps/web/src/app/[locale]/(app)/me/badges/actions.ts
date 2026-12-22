"use server";

import type { ActionResult } from "@/lib/action-result";
import { idempotency, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";

export async function setVisibility(form: FormData): Promise<ActionResult> {
  return settle(
    await call("PATCH", `/v1/me/badges/${text(form, "id")}`, { body: { visibility: text(form, "visibility") } }),
  );
}

export async function removeBadge(form: FormData): Promise<ActionResult> {
  return settle(await call("DELETE", `/v1/me/badges/${text(form, "id")}`));
}

export async function renewBadge(form: FormData): Promise<ActionResult<{ url?: string }>> {
  const result = await call<{ url?: string; status?: string; message?: string }>(
    "POST",
    `/v1/me/badges/${text(form, "id")}/renewals`,
    { headers: idempotency(form), body: {} },
  );
  const settled = await settle(result);
  if (!settled.ok) return settled;
  return {
    ok: true,
    data: { url: result.data?.url },
    message: result.data?.status === "unavailable" ? result.data.message : undefined,
  };
}

export async function linkedinUrl(form: FormData): Promise<ActionResult<{ url: string }>> {
  const result = await call<{ url: string }>("GET", `/v1/me/badges/${text(form, "id")}/linkedin`);
  const settled = await settle(result);
  return settled.ok && result.data
    ? { ok: true, data: { url: result.data.url } }
    : (settled as ActionResult<{ url: string }>);
}
