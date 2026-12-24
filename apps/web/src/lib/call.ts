import "server-only";
import { cookies } from "next/headers";
import { getLocale } from "next-intl/server";
import { isProblem } from "./api/client";
import { type ApiResult, optional, unwrap } from "./api/server";
import { ORG_COOKIE, SESSION_COOKIE } from "./constants";
import { env } from "./env";

type Query = Record<string, string | number | boolean | null | undefined>;

export interface CallOptions {
  query?: Query;
  body?: unknown;
  headers?: Record<string, string>;
  /** Anonymous call (public pages): no token, so the answer never depends on who is looking. */
  anonymous?: boolean;
}

/**
 * A call to tavan-api from the server: the person's token and organisation come from httpOnly cookies and
 * never reach the browser. The API's loosely modelled answers are typed by hand in `./types`.
 */
export async function call<T>(method: string, path: string, options: CallOptions = {}): Promise<ApiResult<T>> {
  const jar = await cookies();
  const headers: Record<string, string> = { "Accept-Language": await getLocale(), ...options.headers };
  const token = jar.get(SESSION_COOKIE)?.value;
  if (token && !options.anonymous) headers.Authorization = `Bearer ${token}`;
  const org = jar.get(ORG_COOKIE)?.value;
  if (org && !options.anonymous) headers["X-Resana-Org"] = org;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(options.query ?? {})) {
    if (value !== undefined && value !== null && value !== "") query.set(key, String(value));
  }
  const url = `${env().API_INTERNAL_URL}${path}${query.size ? `?${query}` : ""}`;
  const response = await fetch(url, {
    method,
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    cache: "no-store",
  });
  const text = response.status === 204 ? "" : await response.text();
  let parsed: unknown;
  try {
    parsed = text ? JSON.parse(text) : undefined;
  } catch {
    parsed = undefined;
  }
  if (response.ok) return { data: (parsed ?? ({} as T)) as T, response };
  return { error: isProblem(parsed) ? parsed : undefined, response };
}

/** GET and unwrap: 401 signs in again, 404 is a 404, anything else unexpected is an error page. */
export async function get<T>(
  path: string,
  query?: Query,
  options: Omit<CallOptions, "query" | "body"> = {},
): Promise<T> {
  return unwrap(await call<T>("GET", path, { ...options, query }));
}

/** GET where 403 and 404 mean "not for you": null instead of an error page. */
export async function getOptional<T>(path: string, query?: Query): Promise<T | null> {
  return optional(await call<T>("GET", path, { query }));
}

export interface Page<T> {
  items: T[];
  next_cursor?: string | null;
}
