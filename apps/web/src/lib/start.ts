import "server-only";
import type { ActionResult } from "./action-result";
import { call } from "./call";
import { idempotency, settle } from "./actions";
import { launchUrl } from "./locale";
import type { ApiResult } from "./api/server";

export interface Started {
  attempt: { id: string; locale?: string };
  token: string;
  player_url: string;
}

/** Start an attempt (practice, badge exam…) with a fresh device id the player will keep, and answer where to go. */
export async function startAttempt(
  path: string,
  body: unknown,
  form: FormData,
): Promise<ActionResult<{ url: string }>> {
  const device = crypto.randomUUID();
  const result: ApiResult<Started> = await call<Started>("POST", path, {
    body,
    headers: { "X-Tavan-Device": device, ...idempotency(form) },
  });
  const settled = await settle(result);
  if (!settled.ok || !result.data) return settled as ActionResult<{ url: string }>;
  return { ok: true, data: { url: launchUrl(result.data, device) } };
}
