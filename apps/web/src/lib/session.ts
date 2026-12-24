import "server-only";
import { cookies } from "next/headers";
import { SESSION_COOKIE } from "./constants";
import { call } from "./call";
import type { Me } from "./types";

export async function hasSession(): Promise<boolean> {
  return (await cookies()).has(SESSION_COOKIE);
}

/** The signed-in user with organisations and permissions here, or null if the session is gone. */
export async function getMe(): Promise<Me | null> {
  const { data, response } = await call<Me>("GET", "/v1/me");
  if (response.status === 401) return null;
  if (!data) throw new Error(`Could not load the current user (${response.status})`);
  return data;
}

export type { Me };
