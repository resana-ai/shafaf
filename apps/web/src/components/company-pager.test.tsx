import { cleanup, render, screen } from "@testing-library/react";
import { UIProvider } from "@resana/ui/provider";
import { afterEach, expect, it } from "vitest";
import { CompanyPager } from "./company-pager";

afterEach(cleanup);

it.each(["fa", "en"] as const)("distinguishes the previous and first company page in %s", (locale) => {
  const query = { industry: "software", city: "yazd", rated: "true", size: "1000+", q: "فروشگاه" };
  const page = { has_previous: true, previous_cursor: "company+05_", next_cursor: "company+07_" };
  const fa = locale === "fa";
  render(
    <UIProvider locale={locale}>
      <CompanyPager page={page} locale={locale} filters={query} />
    </UIProvider>,
  );
  const link = (name: string) => new URL(screen.getByRole<HTMLAnchorElement>("link", { name }).href);
  const prev = link(fa ? "صفحهٔ قبل" : "Previous");
  const first = link(fa ? "صفحهٔ اول" : "First page");
  const next = link(fa ? "صفحهٔ بعد" : "Next");
  expect(Object.fromEntries(prev.searchParams)).toEqual({ ...query, cursor: page.previous_cursor });
  expect(Object.fromEntries(first.searchParams)).toEqual(query);
  expect(Object.fromEntries(next.searchParams)).toEqual({ ...query, cursor: page.next_cursor });
  for (const target of [prev, first, next]) expect(target.pathname).toBe(fa ? "/companies" : "/en/companies");
});
