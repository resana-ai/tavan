"use server";

import type { ActionResult } from "@/lib/action-result";
import { flag, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";

export async function decideAccommodation(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/ops/accommodations/${text(form, "id")}/decision`, {
      body: { approve: flag(form, "approve") },
    }),
  );
}

export async function resolveReport(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/ops/item-reports/${text(form, "id")}/resolve`, {
      body: { accept: flag(form, "accept"), resolution: text(form, "resolution") ?? "—" },
    }),
  );
}
