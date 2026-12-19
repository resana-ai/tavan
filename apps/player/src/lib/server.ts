import "server-only";
import { cookies } from "next/headers";
import { getLocale } from "next-intl/server";
import { ATTEMPT_COOKIE_PREFIX, DEVICE_COOKIE_PREFIX, USER_COOKIE } from "./constants";
import { env } from "./env";

export interface Problem {
  type: string;
  title: string;
  status: number;
  code?: string;
  detail?: string | null;
  [extra: string]: unknown;
}
export interface Result<T> {
  ok: boolean;
  status: number;
  data?: T;
  problem?: Problem;
}

/** A server-side call to tavan-api, as the attempt (its own cookie) or the signed-in person. */
export async function api<T>(
  method: string,
  path: string,
  options: { attempt?: string; user?: boolean; body?: unknown; device?: string } = {},
): Promise<Result<T>> {
  const jar = await cookies();
  const headers: Record<string, string> = { "Accept-Language": await getLocale() };
  const token = options.attempt
    ? jar.get(`${ATTEMPT_COOKIE_PREFIX}${options.attempt}`)?.value
    : options.user
      ? jar.get(USER_COOKIE)?.value
      : undefined;
  if (token) headers.Authorization = `Bearer ${token}`;
  const device =
    options.device ?? (options.attempt ? jar.get(`${DEVICE_COOKIE_PREFIX}${options.attempt}`)?.value : undefined);
  if (device) headers["X-Tavan-Device"] = device;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(`${env().API_INTERNAL_URL}${path}`, {
    method,
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    cache: "no-store",
  }).catch(() => undefined);
  if (!response) return { ok: false, status: 0 };
  const text = response.status === 204 ? "" : await response.text();
  let parsed: unknown;
  try {
    parsed = text ? JSON.parse(text) : undefined;
  } catch {
    parsed = undefined;
  }
  return response.ok
    ? { ok: true, status: response.status, data: parsed as T }
    : { ok: false, status: response.status, problem: parsed as Problem };
}

export async function hasUser(): Promise<boolean> {
  return (await cookies()).has(USER_COOKIE);
}
