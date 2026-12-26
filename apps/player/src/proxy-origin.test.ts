// @vitest-environment node
import "next/dist/server/node-environment-baseline";
import { adapter } from "next/dist/server/web/adapter";
import { getRelativeURL } from "next/dist/shared/lib/router/utils/relativize-url";
import { afterEach, expect, it, vi } from "vitest";
import config from "../next.config";
import proxy from "./proxy";

afterEach(() => {
  vi.unstubAllEnvs();
});

it.each(["127.0.0.1", "[::1]", "localhost", "0.0.0.0"])("keeps locale routing internal on %s", async (host) => {
  // Mirror the build-time flag consumed by the Next.js adapter.
  vi.stubEnv("__NEXT_NO_MIDDLEWARE_URL_NORMALIZE", config.skipProxyUrlNormalize ? "1" : undefined);
  async function route(path: string) {
    const url = `http://${host}:3000${path}`;
    const { response, waitUntil } = await adapter({
      page: "/proxy",
      handler: async (request) => proxy(request),
      request: {
        method: "GET",
        url,
        headers: {
          host: "product.example.test",
          ...(path.includes("_rsc=") && { rsc: "1" }),
        },
        signal: new AbortController().signal,
      },
    });
    await waitUntil;
    const target = response.headers.get("x-middleware-rewrite") ?? response.headers.get("location");
    return target ? getRelativeURL(target, url) : null;
  }

  expect(await route("/a/demo/check?q=abc")).toBe("/fa/a/demo/check?q=abc");
  expect(await route("/a/demo/check?_rsc=demo")).toBe("/fa/a/demo/check?_rsc=demo");
  expect(await route("/fa/a/demo/check?q=abc")).toBe("/a/demo/check?q=abc");
  expect(await route("/en/a/demo/check")).toBeNull();
});
