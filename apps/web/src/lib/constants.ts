import { type BrandId, PRODUCTS } from "@resana/ui/brand";

/** httpOnly cookie with the access token from "Sign in with Resana" (never readable by JS). Core owns the `resana_*` names. */
export const SESSION_COOKIE = "tavan_session";
/** The active organisation, sent to the API as X-Resana-Org. */
export const ORG_COOKIE = "tavan_org";
/** Short-lived state of an OIDC login in flight (state, PKCE verifier, return path), signed. */
export const OIDC_COOKIE = "tavan_oidc";

export const PRODUCT = "tavan" as const;

/** Where the exam is taken: tavan-player (a separate app, so exams scale on their own). */

/** The product's brand art id; the unrendered template falls back to the Resana mark. */
const KNOWN: readonly string[] = PRODUCTS.map((p) => p.id);
export const BRAND_ID = (KNOWN.includes(PRODUCT) ? PRODUCT : "resana") as BrandId;
