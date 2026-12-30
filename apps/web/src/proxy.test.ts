// @vitest-environment node
import { NextRequest } from "next/server";
import { expect, it } from "vitest";
import { LOW_DATA_COOKIE, SESSION_COOKIE } from "./lib/constants";
import proxy from "./proxy";

const rewrite = (path: string, signedIn: boolean) =>
  proxy(
    new NextRequest(`http://site.test${path}`, { headers: signedIn ? { cookie: `${SESSION_COOKIE}=x` } : {} }),
  ).headers.get("x-middleware-rewrite") ?? "";

it("shows a signed-in visitor the private twin of a pay page, in both languages", () => {
  expect(rewrite("/salaries/accountant", true)).toContain("/fa/p/salaries/accountant");
  expect(rewrite("/en/salaries/accountant", true)).toContain("/en/p/salaries/accountant");
  expect(rewrite("/salaries/accountant", false)).not.toContain("/p/");
});

it("keeps the pay of one company on its public page, which has no twin", () => {
  for (const path of ["/companies/diginow/salaries", "/en/companies/diginow/salaries"])
    expect(rewrite(path, true)).not.toContain("/p/");
});

it.each(["", "/fa", "/en"])("keeps embedded pay cards independent of browser preferences at %s", (locale) => {
  const path = `${locale}/embed/salaries/frontend-developer/tehran?theme=light`;
  for (const cookie of ["", `${SESSION_COOKIE}=test; NEXT_LOCALE=${locale === "/en" ? "fa" : "en"}`]) {
    const response = proxy(new NextRequest(`http://site.test${path}`, { headers: { cookie, "Save-Data": "on" } }));
    expect(response.headers.has("set-cookie")).toBe(false);
    expect(response.headers.has("x-middleware-set-cookie")).toBe(false);
    expect(response.headers.get("x-middleware-rewrite") ?? "").not.toContain("/p/");
    if (!locale) expect(response.headers.get("x-middleware-rewrite")).toContain(`/fa${path}`);
  }
});

it.each(["", "/en"])("keeps low-data preferences active on the salary page at %s", (locale) => {
  const url = `http://site.test${locale}/salaries/frontend-developer/tehran`;
  const response = proxy(new NextRequest(url, { headers: { "Save-Data": "on" } }));
  expect(response.cookies.get(LOW_DATA_COOKIE)?.value).toBe("1");
  expect(proxy(new NextRequest(url)).cookies.has(LOW_DATA_COOKIE)).toBe(false);
});
