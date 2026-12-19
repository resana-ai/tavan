import "server-only";
import { z } from "zod";

const schema = z.object({
  API_INTERNAL_URL: z.url().default("http://localhost:8700"),
  APP_URL: z.url().default("http://localhost:3710"),
  /** tavan-web as the browser reaches it (back to the candidate's pages). */
  WEB_URL: z.url().default("http://localhost:3700"),
  OIDC_ISSUER: z.url().default("http://core.localhost:8080"),
  OIDC_PUBLIC_ISSUER: z.url().optional(),
  OIDC_CLIENT_ID: z.string().default("tavan-player"),
  OIDC_CLIENT_SECRET: z.string().optional(),
  OIDC_SCOPES: z.string().default("openid profile tavan.attempts:write core.me:read core.consent:write"),
  SESSION_SECRET: z.string().min(32).default("dev-only-session-secret-change-me-000000"),
});

let cached: z.infer<typeof schema> | undefined;
/** What a real deployment must not run with. The image sets ENVIRONMENT=production. */
function unsafe(value: z.infer<typeof schema>): string[] {
  if (process.env.NEXT_PHASE === "phase-production-build") return []; // an image is built without secrets
  const https = value.APP_URL.startsWith("https://");
  if (process.env.ENVIRONMENT !== "production" && !https) return [];
  return [
    ...(/^(dev-only|change-me)/.test(value.SESSION_SECRET) ? ["SESSION_SECRET must be your own secret"] : []),
    ...(https ? [] : ["APP_URL must be an https address"]),
  ];
}

export function env() {
  if (cached) return cached;
  const value = schema.parse(process.env);
  const wrong = unsafe(value);
  if (wrong.length) throw new Error(`This server does not start: ${wrong.join("; ")}`);
  cached = value;
  return cached;
}
