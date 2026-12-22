import { type NextRequest, NextResponse } from "next/server";
import { ORG_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";

/**
 * The browser never calls the API directly (handbook §7): client components go through this proxy, which adds
 * the httpOnly session token and the active organisation. Only the paths below are reachable; every answer is
 * private. A payslip upload streams through here to the API and is never written anywhere.
 */
const ALLOWED = [
  /^(roles|locations|industries|methodology|companies|captcha|calculator|reference|reviews|interviews|role-suggestions|company-suggestions|content-reports|appeals|takedown-requests|webhook-event-types)(\/|$)/,
  /^(salaries|salary-submissions|me|employer|moderation|ops)(\/|$)/,
];

async function forward(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const joined = path.join("/");
  if (!ALLOWED.some((pattern) => pattern.test(joined)))
    return NextResponse.json({ error: "not found" }, { status: 404 });
  const headers = new Headers();
  for (const name of [
    "content-type",
    "accept-language",
    "idempotency-key",
    "if-match",
    "x-requester-token",
    "x-shafaf-captcha",
  ]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (token) headers.set("authorization", `Bearer ${token}`);
  const org = request.cookies.get(ORG_COOKIE)?.value;
  if (org) headers.set("x-resana-org", org);
  const method = request.method;
  const upstream = await fetch(`${env().API_INTERNAL_URL}/v1/${joined}${request.nextUrl.search}`, {
    method,
    headers,
    body: method === "GET" || method === "HEAD" ? undefined : request.body,
    // @ts-expect-error duplex is required by undici for streamed bodies
    duplex: "half",
    cache: "no-store",
    redirect: "manual",
  }).catch(() => null);
  if (upstream === null)
    return NextResponse.json(
      { code: "upstream_unavailable", title: "Service unavailable", status: 503 },
      { status: 503 },
    );
  const response = new NextResponse(upstream.status === 204 ? null : upstream.body, { status: upstream.status });
  for (const name of [
    "content-type",
    "etag",
    "location",
    "retry-after",
    "ratelimit-remaining",
    "idempotent-replayed",
  ]) {
    const value = upstream.headers.get(name);
    if (value) response.headers.set(name, value);
  }
  response.headers.set("cache-control", "private, no-store");
  return response;
}

export { forward as GET, forward as POST, forward as PUT, forward as PATCH, forward as DELETE };
