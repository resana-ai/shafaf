// @vitest-environment node
import { NextRequest } from "next/server";
import { expect, it } from "vitest";
import { SESSION_COOKIE } from "./lib/constants";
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
