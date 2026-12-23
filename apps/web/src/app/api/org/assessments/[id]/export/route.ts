import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";

/** CSV or XLSX of an assessment's results; the API wants the person's token and organisation, which only this server holds. */
export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const format = request.nextUrl.searchParams.get("format") === "xlsx" ? "xlsx" : "csv";
  const jar = await cookies();
  if (!/^asm_[A-Za-z0-9]+$/.test(id) || !jar.has(SESSION_COOKIE)) return new Response(null, { status: 404 });
  const upstream = await fetch(`${env().API_INTERNAL_URL}/v1/assessments/${id}/results/exports`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${jar.get(SESSION_COOKIE)?.value}`,
      "X-Resana-Org": jar.get(ORG_COOKIE)?.value ?? "",
      "Content-Type": "application/json",
      "Idempotency-Key": crypto.randomUUID(),
    },
    body: JSON.stringify({ format }),
    cache: "no-store",
  });
  if (!upstream.ok)
    return new Response(null, { status: upstream.status === 403 || upstream.status === 404 ? upstream.status : 502 });
  const type =
    format === "xlsx" ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" : "text/csv; charset=utf-8";
  return new Response(upstream.body, {
    headers: {
      "Content-Type": type,
      "Content-Disposition": `attachment; filename="tavan-${id}.${format}"`,
      "Cache-Control": "no-store",
    },
  });
}
