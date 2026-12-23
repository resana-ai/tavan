"use server";

import { cookies } from "next/headers";
import { getLocale } from "next-intl/server";
import type { ActionResult } from "@/lib/action-result";
import { idempotency, int, settle, text } from "@/lib/actions";
import { call } from "@/lib/call";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";
import { latin } from "@/lib/form";

const LETTERS = "abcdefghij";

export async function createItem(form: FormData): Promise<ActionResult<{ id: string }>> {
  const type = text(form, "type") ?? "mcq_single";
  const body: Record<string, unknown> = {
    type,
    body_md: text(form, "body_md") ?? "",
    skill_ids: (text(form, "skill") ?? "general").split(/[,،\s]+/).filter(Boolean),
    lang:
      /[a-zA-Z]/.test(text(form, "body_md") ?? "") && !/[\u0600-\u06FF]/.test(text(form, "body_md") ?? "")
        ? "en"
        : "fa",
    explanation_md: text(form, "explanation_md") ?? null,
    alt_text: text(form, "alt_text") ?? null,
  };
  if (type === "mcq_single" || type === "mcq_multi") {
    const lines = (text(form, "options") ?? "")
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean)
      .slice(0, 10);
    body.options = lines.map((line, i) => ({ id: LETTERS[i], text_md: line.replace(/^\*\s*/, "") }));
    body.key = { correct: lines.flatMap((line, i) => (line.startsWith("*") ? [LETTERS[i]] : [])) };
  } else if (type === "numeric") {
    const value = latin(text(form, "key") ?? "").replace("٫", ".");
    if (!value || !Number.isFinite(Number(value))) {
      const title = (await getLocale()) === "en" ? "Enter a numeric answer." : "پاسخ عددی را وارد کنید.";
      return { ok: false, error: { status: 422, title, fields: { key: title } } };
    }
    body.key = { value: Number(value), tolerance: 0 };
  } else if (type === "short")
    body.key = {
      accept: (text(form, "key") ?? "")
        .split("|")
        .map((s) => s.trim())
        .filter(Boolean),
    };
  else if (type === "essay") {
    body.rubric = {
      criteria: (text(form, "options") ?? "")
        .split(/\r?\n/)
        .filter(Boolean)
        .map((line, i) => {
          const [title, max] = line.split("|");
          return { id: `c${i + 1}`, title: (title ?? "").trim(), max: Number(latin(max ?? "")) || 3 };
        }),
    };
  }
  const result = await call<{ id: string }>("POST", "/v1/items", { body, headers: idempotency(form) });
  const settled = await settle(result);
  return settled.ok ? { ok: true, data: { id: result.data?.id ?? "" } } : settled;
}

export async function itemAction(form: FormData): Promise<ActionResult<unknown>> {
  const action = text(form, "action") ?? "";
  const id = text(form, "id") ?? "";
  const body = action === "approve" ? { self_review: form.get("self") === "on" } : {};
  const result = await call<unknown>("POST", `/v1/items/${id}/${action}`, { body, headers: idempotency(form) });
  return settle(result);
}

export async function aiDraft(form: FormData): Promise<ActionResult<{ made: number }>> {
  const locale = (await getLocale()) === "en" ? "en" : "fa";
  const result = await call<unknown[]>("POST", `/v1/assessments/${text(form, "assessment_id")}/ai-drafts`, {
    body: { skill: text(form, "skill") ?? "general", count: int(form, "count") ?? 5, locale },
    headers: idempotency(form),
  });
  const settled = await settle(result);
  return settled.ok ? { ok: true, data: { made: Array.isArray(result.data) ? result.data.length : 0 } } : settled;
}

export interface ImportSummary {
  ok: number;
  bad: number;
  failedRows: number[];
}

export async function importItems(form: FormData): Promise<ActionResult<ImportSummary>> {
  const file = form.get("file");
  if (!(file instanceof File) || file.size === 0)
    return { ok: false, error: { status: 422, title: "—", fields: { file: "—" } } };
  const jar = await cookies();
  const upload = new FormData();
  upload.set("file", file);
  const response = await fetch(`${env().API_INTERNAL_URL}/v1/items/imports`, {
    method: "POST",
    body: upload,
    headers: {
      Authorization: `Bearer ${jar.get(SESSION_COOKIE)?.value ?? ""}`,
      "X-Resana-Org": jar.get(ORG_COOKIE)?.value ?? "",
      "Idempotency-Key": idempotency(form)["Idempotency-Key"],
    },
    cache: "no-store",
  });
  const body = (await response.json().catch(() => ({}))) as {
    accepted?: number;
    imported?: number;
    created?: number;
    errors?: unknown[];
    rows?: { row?: number; ok?: boolean }[];
    title?: string;
  };
  if (
    !response.ok ||
    !body ||
    (!Array.isArray(body.rows) && body.accepted == null && body.imported == null && body.created == null)
  ) {
    const title =
      (await getLocale()) === "en"
        ? "Import unconfirmed. Check the list before trying again."
        : "ورود سؤال‌ها تأیید نشد. پیش از تلاش دوباره فهرست را بررسی کنید.";
    return { ok: false, error: { status: response.ok ? 502 : response.status, title: body?.title ?? title } };
  }
  const bad = body.errors?.length ?? body.rows?.filter((r) => r.ok === false).length ?? 0;
  const failedRows = (body.rows ?? []).flatMap((r) => (r.ok === false && typeof r.row === "number" ? [r.row] : []));
  return settle({
    response,
    data: { ok: body.accepted ?? body.imported ?? body.created ?? (body.rows?.length ?? 0) - bad, bad, failedRows },
  });
}
