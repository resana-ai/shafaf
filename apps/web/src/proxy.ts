// Next.js 16 renamed middleware.ts to proxy.ts: locale routing (next-intl), a session gate, and the
// split between the shared public pages and their signed-in twins (full data is never in a shared cache).
import { NextRequest, NextResponse } from "next/server";
import createMiddleware from "next-intl/middleware";
import { LOW_DATA_COOKIE, SESSION_COOKIE } from "./lib/constants";
import { keepInternal } from "./lib/keep-internal";
import { routing } from "./i18n/routing";

const intl = createMiddleware(routing);
const cardLocale = createMiddleware({ ...routing, localeCookie: false });

/** Pages that need "Sign in with Resana" (paths without the locale prefix). */
const PROTECTED = [/^\/(contribute|me|employer|console)(\/|$)/, /^\/salaries\/compare(\/|$)/];
/** Public pages whose depth depends on who looks: a signed-in visitor gets the private twin under /p. */
const TWINNED = [/^\/salaries\/(?!compare$|remote$)[^/]+(\/[^/]+)?$/, /^\/salaries\/remote$/];

export default function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const locale = /^\/(fa|en)(?=\/|$)/.exec(pathname)?.[1];
  const bare = pathname.replace(/^\/(fa|en)(?=\/|$)/, "") || "/";
  const signedIn = request.cookies.has(SESSION_COOKIE);
  // Private headers are supplied here, never taken from the browser. A stale
  // access cookie can survive until the API handles a nested page request.
  request.headers.delete("x-resana-return-to");
  // The same public, cacheable card is shown in third-party frames. Preserve
  // locale rewrites without changing the viewer's language or data settings.
  if (/^\/embed\/salaries\/[^/]+\/[^/]+\/?$/.test(bare)) {
    return keepInternal(cardLocale(request), request);
  }
  // A private salary twin must resume on the visible URL, never its internal /p rewrite.
  const signedTwin = signedIn && TWINNED.some((pattern) => pattern.test(bare));
  if (signedTwin || PROTECTED.some((pattern) => pattern.test(bare))) {
    const query = new URLSearchParams(search);
    query.delete("_rsc");
    const destination = pathname + (query.size ? "?" + query.toString() : "");
    if (!signedIn) {
      const login = new URL("/api/auth/login", request.url);
      login.searchParams.set("returnTo", destination);
      // Never replay a submitted form on the sign-in endpoint.
      return NextResponse.redirect(login, request.method === "GET" || request.method === "HEAD" ? 307 : 303);
    }
    request.headers.set("x-resana-return-to", destination);
  }
  let target = request;
  if (signedTwin) {
    const url = new URL(request.url);
    url.pathname = `${locale ? `/${locale}` : ""}/p${bare}`;
    target = new NextRequest(url, request);
  }
  let response = keepInternal(intl(target), request);
  // next-intl rewrites only the default locale's bare paths; for /en/... the twin has to be rewritten here
  if (target !== request && !response.headers.get("x-middleware-rewrite")) {
    response = NextResponse.rewrite(new URL(`${target.nextUrl.pathname}${target.nextUrl.search}`, request.url), {
      headers: response.headers,
    });
  }
  // Save-Data (or the visitor's own switch) turns the low-data mode on for server-rendered charts
  if (request.headers.get("save-data") === "on" && !request.cookies.has(LOW_DATA_COOKIE)) {
    response.cookies.set(LOW_DATA_COOKIE, "1", { path: "/", maxAge: 86400, sameSite: "lax" });
  }
  return response;
}

export const config = {
  matcher: ["/", "/((?!api|_next|_vercel|.*\\..*).*)"],
};
