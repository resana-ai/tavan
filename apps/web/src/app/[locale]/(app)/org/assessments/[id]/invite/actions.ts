"use server";

import { getLocale } from "next-intl/server";
import type { ActionResult } from "@/lib/action-result";
import { idempotency, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";
import { env } from "@/lib/env";
import { SESSION_COOKIE, ORG_COOKIE } from "@/lib/constants";
import { cookies } from "next/headers";
import { timingError, timingValue } from "../../timing";

export interface InviteSummary {
  sent: number;
  skipped: { row?: number; reason?: string; name?: string }[];
  links: { name: string; link: string }[];
  remaining: number | null;
}

interface Out {
  items: { link?: string; candidate?: { name: string } }[];
  skipped: { row?: number; reason?: string; name?: string }[];
  quota?: { employer_attempts_remaining?: number };
}

function summarize(out: Out): InviteSummary {
  return {
    sent: out.items.length,
    skipped: out.skipped,
    links: out.items
      .filter((i) => i.link)
      .map((i, n) => ({ name: i.candidate?.name ?? String(n + 1), link: i.link as string })),
    remaining: out.quota?.employer_attempts_remaining ?? null,
  };
}

/** One candidate per line: `name, email-or-mobile, external_ref`. */
function parseRows(raw: string) {
  return raw
    .split(/\r?\n/)
    .map((line) => line.split(/[,،\t]/).map((part) => part.trim()))
    .filter((cols) => cols[0])
    .map(([name, contact, ref]) => ({
      name: name ?? "",
      ...(contact?.includes("@") ? { email: contact } : contact ? { phone: contact } : {}),
      ...(ref ? { external_ref: ref } : {}),
    }));
}

export async function inviteCandidates(form: FormData): Promise<ActionResult<InviteSummary>> {
  const candidates = parseRows(text(form, "rows") ?? "");
  if (candidates.length === 0) return { ok: false, error: { status: 422, title: "—", fields: { rows: "—" } } };
  const days = timingValue("deadline_days", form.get("deadline_days"));
  if (days === undefined) return timingError("deadline_days", await getLocale());
  const result = await call<Out>("POST", `/v1/assessments/${text(form, "id")}/invitations`, {
    headers: idempotency(form),
    body: {
      channel: text(form, "channel") ?? "link",
      candidates,
      message: text(form, "message") ?? null,
      deadline_at: days ? new Date(Date.now() + days * 86_400_000).toISOString() : null,
    },
  });
  const settled = await settle(result);
  return settled.ok && result.data
    ? { ok: true, data: summarize(result.data) }
    : (settled as ActionResult<InviteSummary>);
}

export async function inviteFromCsv(form: FormData): Promise<ActionResult<InviteSummary>> {
  const file = form.get("file");
  if (!(file instanceof File) || file.size === 0)
    return { ok: false, error: { status: 422, title: "—", fields: { file: "—" } } };
  const jar = await cookies();
  const upload = new FormData();
  upload.set("file", file);
  const url = `${env().API_INTERNAL_URL}/v1/assessments/${text(form, "id")}/invitation-imports?channel=${text(form, "channel") ?? "link"}`;
  const response = await fetch(url, {
    method: "POST",
    body: upload,
    headers: {
      Authorization: `Bearer ${jar.get(SESSION_COOKIE)?.value ?? ""}`,
      "X-Resana-Org": jar.get(ORG_COOKIE)?.value ?? "",
      "Idempotency-Key": idempotency(form)["Idempotency-Key"],
    },
    cache: "no-store",
  });
  const body = (await response.json().catch(() => undefined)) as Out | undefined;
  return response.ok && body
    ? { ok: true, data: summarize(body) }
    : { ok: false, error: { status: response.status, title: (body as { title?: string } | undefined)?.title ?? "—" } };
}
