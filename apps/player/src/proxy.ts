// Next.js 16 proxy (formerly middleware): locale routing only. The player has no page-level sign-in gate:
// an attempt is reached with its own short-lived token, an invitation link or "Sign in with Resana" on the landing page.
import type { NextRequest } from "next/server";
import createMiddleware from "next-intl/middleware";
import { routing } from "./i18n/routing";
import { keepInternal } from "./lib/keep-internal";

const intl = createMiddleware(routing);

export default function proxy(request: NextRequest) {
  return keepInternal(intl(request), request);
}

export const config = {
  matcher: ["/", "/((?!api|_next|_vercel|sw\\.js|.*\\..*).*)"],
};
