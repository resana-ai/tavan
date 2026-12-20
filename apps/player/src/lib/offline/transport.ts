import type { Net, NetResponse } from "./types";

/** The browser's `Net`: same-origin calls to the player's own BFF, which adds the attempt token and device id from httpOnly cookies. */
export function browserNet(): Net {
  return async ({ method, path, body, headers }): Promise<NetResponse> => {
    const response = await fetch(`/api/tv${path}`, {
      method,
      headers: { ...(body !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      credentials: "same-origin",
    });
    let json: unknown = null;
    try {
      json = response.status === 204 ? null : await response.json();
    } catch {
      json = null;
    }
    const retry = Number(response.headers.get("retry-after"));
    return { status: response.status, json, retryAfter: Number.isFinite(retry) ? retry : undefined };
  };
}
