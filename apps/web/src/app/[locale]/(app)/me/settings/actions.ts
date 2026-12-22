"use server";

import type { ActionResult } from "@/lib/action-result";
import { ifMatch } from "@/lib/api/server";
import { int, list, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";

export async function saveSettings(form: FormData): Promise<ActionResult> {
  return settle(
    await call("PATCH", "/v1/me/settings", {
      headers: ifMatch(int(form, "version") ?? 1),
      body: {
        practice_feedback_mode: text(form, "practice_feedback_mode"),
        badge_default_visibility: text(form, "badge_default_visibility"),
        notification_channels: list(form, "channels"),
      },
    }),
  );
}
