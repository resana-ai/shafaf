import "server-only";
import { cookies, headers as requestHeaders } from "next/headers";
import { notFound, permanentRedirect, redirect } from "next/navigation";
import { connection } from "next/server";
import { env } from "./env";
import { ORG_COOKIE, SESSION_COOKIE } from "./constants";

export interface Problem {
  type: string;
  title: string;
  status: number;
  detail?: string | null;
  code: string;
  trace_id?: string;
  [key: string]: unknown;
}

/** An API answer a page cannot show (5xx, 403…); error.tsx renders it with its trace id. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly problem?: Problem,
  ) {
    super(problem?.title ?? `API request failed (${status})`);
    this.name = "ApiError";
  }
}

export interface Result<T> {
  ok: boolean;
  status: number;
  data: T | null;
  problem: Problem | null;
  headers: Headers;
}

interface Options {
  method?: string;
  body?: unknown;
  /** Send the visitor's token (the response is private and never cached). Public reads leave it off. */
  auth?: boolean;
  /** Cache tags and window for public reads: a data version or a published review revalidates them. */
  tags?: string[];
  revalidate?: number;
  headers?: Record<string, string>;
  org?: string;
}

/**
 * One call to shafaf-api. Public reads carry no cookie, so they may be cached and shared. A page whose public read
 * failed is never stored: the image is built without an API, and an empty list from then must not greet visitors.
 */
export async function call<T>(path: string, options: Options = {}): Promise<Result<T>> {
  const { API_INTERNAL_URL, REVALIDATE_SECONDS } = env();
  const headers: Record<string, string> = { "Accept-Language": "fa", ...options.headers };
  if (options.body !== undefined && !(options.body instanceof FormData)) headers["Content-Type"] = "application/json";
  if (options.auth) {
    const jar = await cookies();
    const token = jar.get(SESSION_COOKIE)?.value;
    if (token) headers.Authorization = `Bearer ${token}`;
    const org = options.org ?? jar.get(ORG_COOKIE)?.value;
    if (org) headers["X-Resana-Org"] = org;
  }
  const init: RequestInit & { next?: { revalidate?: number; tags?: string[] } } = {
    method: options.method ?? "GET",
    headers,
    body:
      options.body === undefined
        ? undefined
        : options.body instanceof FormData
          ? options.body
          : JSON.stringify(options.body),
    redirect: "manual",
  };
  const stored = !options.auth && (options.method ?? "GET") === "GET";
  if (!stored) init.cache = "no-store";
  else init.next = { revalidate: options.revalidate ?? REVALIDATE_SECONDS, tags: options.tags };
  // Next takes `next` out of init, so what was asked for is remembered above
  const response = await fetch(`${API_INTERNAL_URL}${path}`, init).catch(() => null);
  if ((response === null || response.status >= 500 || response.status === 429) && stored) await connection();
  if (response === null) return { ok: false, status: 503, data: null, problem: null, headers: new Headers() };
  if (options.auth && response.status === 401) {
    const target = (await requestHeaders()).get("x-resana-return-to");
    if (target) redirect("/api/auth/login?returnTo=" + encodeURIComponent(target));
  }
  const kind = response.headers.get("content-type") ?? "";
  const body = response.status === 204 || !kind.includes("json") ? null : await response.json().catch(() => null);
  const ok = response.status < 400;
  return {
    ok,
    status: response.status,
    data: ok ? (body as T) : null,
    problem: !ok && body ? (body as Problem) : null,
    headers: response.headers,
  };
}

/** The body of a successful call; a gone session signs in again, a missing resource is a 404. */
export function unwrap<T>(result: Result<T>): T {
  if (result.status === 401) redirect("/api/auth/login");
  if (result.status === 404) notFound();
  if (result.status === 301) {
    // Only a merged company has a legitimate move. A malformed upstream
    // redirect should never send a visitor outside this product.
    const target = result.headers.get("location") ?? "";
    if (!target.startsWith("/v1/companies/") || /[\\\s]/.test(target)) throw new ApiError(502);
    const parsed = new URL(target, "https://shafaf.invalid");
    if (!parsed.pathname.startsWith("/v1/companies/")) throw new ApiError(502);
    permanentRedirect(parsed.pathname.slice(3) + parsed.search);
  }
  if (!result.ok || result.data === null) throw new ApiError(result.status, result.problem ?? undefined);
  return result.data;
}

/** Like {@link unwrap}, but a 403 or 404 becomes null so a page can hide what the caller may not see. */
export function optional<T>(result: Result<T>): T | null {
  if (result.status === 403 || result.status === 404 || result.status === 422) return null;
  return unwrap(result);
}

export async function hasSession(): Promise<boolean> {
  return (await cookies()).has(SESSION_COOKIE);
}
