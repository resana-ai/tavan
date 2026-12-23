import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import { SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";

/** The holder's badge image (PNG with the Open Badges data baked in) and QR (SVG): the API wants the person's token, which only this server holds. */
const FILES: Record<string, { path: string; type: string; disposition?: string }> = {
  image: { path: "image.png", type: "image/png", disposition: "attachment" },
  qr: { path: "qr.svg", type: "image/svg+xml" },
};

export async function GET(_request: NextRequest, { params }: { params: Promise<{ id: string; kind: string }> }) {
  const { id, kind } = await params;
  const file = FILES[kind];
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!file || !token || !/^bdg_[A-Za-z0-9]+$/.test(id)) return new Response(null, { status: 404 });
  const upstream = await fetch(`${env().API_INTERNAL_URL}/v1/me/badges/${id}/${file.path}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!upstream.ok) return new Response(null, { status: upstream.status === 404 ? 404 : 502 });
  const headers = new Headers({
    "Content-Type": file.type,
    "Cache-Control": "private, max-age=300",
    "X-Content-Type-Options": "nosniff",
  });
  if (file.disposition) headers.set("Content-Disposition", `${file.disposition}; filename="tavan-badge-${id}.png"`);
  return new Response(upstream.body, { headers });
}
