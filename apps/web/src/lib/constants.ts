import { type BrandId, PRODUCTS } from "@resana/ui/brand";

/** httpOnly cookie with the access token from "Sign in with Resana" (never readable by JS). */
export const SESSION_COOKIE = "shafaf_session";
/** The active organisation, sent to the API as X-Resana-Org (employer pages). */
export const ORG_COOKIE = "shafaf_org";
/** Short-lived state of an OIDC login in flight (state, PKCE verifier, return path), signed. */
export const OIDC_COOKIE = "shafaf_oidc";
/** The visitor's choice of the low-data mode (tables only, no charts); also switched on by Save-Data. */
export const LOW_DATA_COOKIE = "shafaf_low_data";

export const PRODUCT = "shafaf" as const;
const KNOWN: readonly string[] = PRODUCTS.map((p) => p.id);
export const BRAND_ID = (KNOWN.includes(PRODUCT) ? PRODUCT : "resana") as BrandId;
