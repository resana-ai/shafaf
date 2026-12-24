import "server-only";
import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { ORG_COOKIE, SESSION_COOKIE } from "./constants";

export interface SessionUser {
  id: string;
  name: string;
  orgs: string[];
  org: string | null;
  scopes: string[];
}

/** The person behind the session cookie, read from the access token's claims (the API verifies the token itself). */
export async function getSession(): Promise<SessionUser | null> {
  const jar = await cookies();
  const token = jar.get(SESSION_COOKIE)?.value;
  if (!token) return null;
  try {
    const claims = JSON.parse(Buffer.from(token.split(".")[1] ?? "", "base64url").toString("utf8")) as {
      sub?: string;
      name?: string;
      preferred_username?: string;
      orgs?: string[];
      scope?: string;
      exp?: number;
    };
    if (!claims.sub || (claims.exp && claims.exp * 1000 < Date.now())) return null;
    const orgs = claims.orgs ?? [];
    const remembered = jar.get(ORG_COOKIE)?.value;
    return {
      id: claims.sub,
      name: claims.name ?? claims.preferred_username ?? "",
      orgs,
      org: orgs.includes(remembered ?? "") ? (remembered ?? null) : (orgs[0] ?? null),
      scopes: (claims.scope ?? "").split(" ").filter(Boolean),
    };
  } catch {
    return null;
  }
}

export async function requireSession(): Promise<SessionUser> {
  const session = await getSession();
  if (!session) {
    const destination = (await headers()).get("x-resana-return-to");
    redirect(destination ? "/api/auth/login?returnTo=" + encodeURIComponent(destination) : "/api/auth/login");
  }
  return session;
}
