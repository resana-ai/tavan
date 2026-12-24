import "server-only";
import { z } from "zod";

/** Server-side configuration, validated once. Values come from the Helm ConfigMap / ExternalSecret. */
const schema = z.object({
  API_INTERNAL_URL: z.url().default("http://localhost:8700"),
  APP_URL: z.url().default("http://localhost:3700"),
  /** The API as browsers and verifiers reach it (public credential links). */
  PUBLIC_API_URL: z.url().default("http://localhost:8700"),
  /** tavan-player as the browser reaches it: exams, invitations, continuing on another device. */
  PLAYER_URL: z.url().default("http://localhost:3710"),
  /** Show the local stand-ins for a payment (dev stack only). */
  DEV_TOOLS: z.stringbool().default(false),
  OIDC_ISSUER: z.url().default("http://core.localhost:8080"),
  /** Issuer as the browser sees it, when it differs from the in-cluster address (local compose). */
  OIDC_PUBLIC_ISSUER: z.url().optional(),
  OIDC_CLIENT_ID: z.string().default("tavan-web"),
  OIDC_CLIENT_SECRET: z.string().optional(),
  OIDC_SCOPES: z
    .string()
    .default(
      "openid profile email tavan.attempts:write tavan.badges:read tavan.badges:write tavan.assessments:read tavan.assessments:write tavan.invitations:write tavan.results:read tavan.items:write tavan.reviews:write tavan.org:admin tavan.sandbox:write core.me:read core.orgs:read core.ai:use core.agents:write core.approvals:write",
    ),
  SESSION_SECRET: z.string().min(32).default("dev-only-session-secret-change-me-000000"),
});

export type Env = z.infer<typeof schema>;

let cached: Env | undefined;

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

export function env(): Env {
  if (cached) return cached;
  const value = schema.parse(process.env);
  const wrong = unsafe(value);
  if (wrong.length) throw new Error(`This server does not start: ${wrong.join("; ")}`);
  cached = value;
  return cached;
}
