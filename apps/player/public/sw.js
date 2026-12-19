/* Only anonymous offline instructions and immutable assets enter Cache Storage.
 * Private pages, server components, API calls and answers are never cached. */
const STATIC = "tavan-static-v1";
const SHELL = "tavan-recovery-v2";
const shellPath = (locale) => (locale === "en" ? "/en/offline" : "/offline");

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => {
  event.waitUntil(Promise.all([caches.delete("tavan-pages-v1"), self.clients.claim()]));
});

async function asset(request) {
  const cache = await caches.open(STATIC);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response.ok && !response.redirected) {
    await cache.put(request, response.clone()).catch(() => {});
  }
  return response;
}

// The initial scripts usually arrived before this worker took control.
// Prime just the scripts, fonts and styles used by the public recovery page.
async function prepare(locale) {
  const path = shellPath(locale);
  const page = await fetch(path, { cache: "no-store", credentials: "omit", redirect: "error" });
  if (!page.ok || !page.headers.get("content-type")?.includes("text/html")) return;
  const markup = await page.clone().text();
  const links = new Set([...markup.matchAll(/(?:href|src)="(\/_next\/static\/[^"]+)"/g)].map((match) => match[1]));
  if (!links.size) return;
  await Promise.all(
    [...links].map(async (file) => {
      const response = await asset(new Request(file, { credentials: "omit" }));
      if (!response.ok) throw new Error("Incomplete offline shell");
    }),
  );
  await (await caches.open(SHELL)).put(path, page);
}

self.addEventListener("message", (event) => {
  if (event.data?.type === "prepare") {
    event.waitUntil(prepare(event.data.locale).catch(() => {}));
  }
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/_next/static/")) {
    event.respondWith(asset(request));
  } else if (request.mode === "navigate" && !url.search && /^\/(?:en\/)?a\/att_[A-Za-z0-9]+\//.test(url.pathname)) {
    const en = url.pathname.startsWith("/en/");
    event.respondWith(
      fetch(request).catch(async () => {
        const page = await (await caches.open(SHELL)).match(shellPath(en ? "en" : "fa"), { ignoreVary: true });
        return (
          page ??
          new Response(en ? "Reconnect and refresh the page." : "پس از اتصال، صفحه را دوباره بارگذاری کنید.", {
            status: 503,
            headers: { "Content-Type": "text/plain;charset=utf-8" },
          })
        );
      }),
    );
  }
});
