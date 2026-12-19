import { type BrandId } from "@resana/ui/brand";

/** Resana sign-in of the person starting an invitation or public-link attempt (never Core's own cookie names). */
export const USER_COOKIE = "tavan_player_session";
export const OIDC_COOKIE = "tavan_player_oidc";
/** Per-attempt token cookie: `tavan_at_<attemptId>`; httpOnly, so page scripts never see it. */
export const ATTEMPT_COOKIE_PREFIX = "tavan_at_";
export const PRODUCT = "tavan" as const;
/** Per-attempt device id cookie (`tavan_dv_<attemptId>`): which browser the attempt currently runs on. Also httpOnly. */
export const DEVICE_COOKIE_PREFIX = "tavan_dv_";
export const BRAND_ID: BrandId = "tavan";
