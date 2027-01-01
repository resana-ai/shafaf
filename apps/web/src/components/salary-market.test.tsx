import { UIProvider } from "@resana/ui/provider";
import { render, screen, within } from "@testing-library/react";
import { createTranslator } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { loadAccess, loadSalary } from "@/lib/salary";
import { RemotePageBody } from "./remote-page";
import { resolve, salaryMetadata, SalaryPageBody } from "./salary-page";
import { SalaryView } from "./salary-view";
import { TrendChart } from "./trend-chart";

const { call, scope } = vi.hoisted(() => ({ call: vi.fn(), scope: { lang: "en" as "fa" | "en" } }));
vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
vi.mock("@/lib/api", () => ({
  call,
  unwrap: (r: { data: unknown }) => r.data,
  optional: (r: { data: unknown }) => r.data,
}));
vi.mock("@/lib/env", () => ({ env: () => ({ APP_URL: "http://localhost:3385" }) }));
vi.mock("@/lib/session", () => ({ getSession: async () => null }));
vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("missing market");
  },
}));
vi.mock("next-intl/server", () => ({
  setRequestLocale: (locale: "en" | "fa") => {
    scope.lang = locale;
  },
  getTranslations: async (input: "salaries" | "common" | { locale: "fa" | "en"; namespace: "salaries" }) => {
    const locale = typeof input === "string" ? scope.lang : input.locale;
    return createTranslator({
      locale,
      messages: locale === "en" ? en : fa,
      namespace: typeof input === "string" ? input : input.namespace,
    });
  },
}));

const role = { id: "r7", slug: "product-design", title_en: "Product design", title_fa: "طراحی محصول", has_data: true };
const city = { id: "city:tehran", name_fa: "تهران", name_en: "Tehran" };
const range = { min: 200000000, max: 300000000, currency: "IRR" };
const summary = {
  status: "ok",
  role,
  location: city,
  level: "city",
  confidence: "high",
  n_bucket: "10-24",
  access: { level: "public" },
  p50_range: range,
  cpi_base_month: "1404-02",
  data_version: "v11",
};
const points = [250000000, null, 270000000, 265000000].map((p50, i) => ({ year: 1404, season: i + 1, p50 }));
const detail = {
  ...summary,
  access: { level: "full", daily_views_remaining: 2 },
  p50_range: undefined,
  percentiles: { p25: { amount: 200000000 }, p50: { amount: 260000000 }, p75: { amount: 300000000 } },
};
const t = en.salaries;
const answer = (data: unknown, status = 200) => ({ data, ok: status === 200, status });
function catalogue(data: unknown, status = 200) {
  call.mockImplementation(async (path: string) => {
    switch (path.split("?")[0]) {
      case "/v1/roles":
        return answer({ items: [role] });
      case "/v1/roles/product-design":
        return answer(role);
      case "/v1/locations":
        return answer({ items: [city] });
      case "/v1/me/access":
        return answer({ level: "full" });
      case "/v1/salaries":
      case "/v1/salaries/remote":
        return answer(data, status);
      case "/v1/salaries/advertised":
        return answer(summary);
      case "/v1/salaries/trends":
        return answer({ series: { nominal: points, real: points } });
      case "/v1/salaries/distribution":
        return answer({ bins: [{ from: range.min, to: range.max, share_percent: 100 }] });
      case "/v1/salaries/coverage":
        return answer({
          items: ["all", "12+"].map((experience_band) => ({
            location: city.id,
            level: "city",
            name_fa: city.name_fa,
            experience_band,
          })),
        });
      default:
        return answer(null, 404);
    }
  });
}
afterEach(() => {
  call.mockReset();
  scope.lang = "en";
});

async function market(auth: boolean, locale: "en" | "fa" = "en") {
  scope.lang = locale;
  const app = await SalaryView({
    role,
    location: city.id,
    locale,
    auth,
    experience: "12+",
    basis: "nominal",
    pay: "gross",
    locationName: city.name_en,
    cityNames: { [city.id]: locale === "en" ? city.name_en : city.name_fa },
  });
  return render(<UIProvider locale={locale}>{app}</UIProvider>);
}

it("uses exactly the public salary calls and a recoverable sign-in destination for readers", async () => {
  catalogue(summary);
  await market(false);
  expect(screen.getByTestId("median-range")).toBeVisible();
  expect(screen.getByRole("link", { name: t.signin })).toBeVisible();
  expect(screen.queryByRole("group", { name: t.experience })).toBeNull();
  expect(screen.queryByRole("table", { name: t.trend })).toBeNull();
  expect(call).toHaveBeenCalledTimes(3);
  expect(call.mock.calls.every(([, opt]) => opt.auth === undefined)).toBe(true);
  expect(screen.getByTestId("embed").querySelector("iframe")?.src).toContain("/embed/salaries/");
});

it("does not send signed-in readers without full access back through sign-in", async () => {
  catalogue(summary);
  await market(true, "fa");
  expect(screen.queryByRole("link", { name: fa.salaries.signin })).toBeNull();
  expect(screen.getByText(fa.salaries.unlockBody)).toBeVisible();
  expect(call.mock.calls[0]![1]).toEqual({ auth: true });
  expect(call).toHaveBeenCalledTimes(3);
});

it("keeps the plus in 12+ through all signed-in filters, additional charts and the city picker", async () => {
  catalogue(detail);
  await market(true);
  expect(screen.getByText("26,000,000")).toBeVisible();
  const filters = within(screen.getByRole("group", { name: t.experience }));
  const links = filters.getAllByRole("link");
  const current = links.filter((link) => link.getAttribute("aria-current"));
  expect(current).toHaveLength(3);
  const queryOf = (link: HTMLElement) => new URL((link as HTMLAnchorElement).href).searchParams;
  for (const link of [
    ...current,
    filters.getByRole("link", { name: t.net }),
    filters.getByRole("link", { name: t.real }),
  ]) {
    expect(queryOf(link).get("experience")).toBe("12+");
  }
  const choice = screen.getByRole("link", { name: "Tehran" });
  expect(queryOf(choice).get("basis")).toBe("nominal");
  expect(queryOf(choice).get("pay")).toBe("gross");
  expect(queryOf(choice).get("experience")).toBe("12+");
  expect(screen.queryByRole("link", { name: city.name_fa })).toBeNull();
  const trends = screen.getByRole("table", { name: t.trend });
  expect(within(trends).getAllByText(t.trendGap)).toHaveLength(2);
  expect(screen.getByText(t.viewsLeft + ":")).toBeVisible();
  expect(within(screen.getByRole("table", { name: t.distribution })).getByText("100%")).toBeVisible();
  const tails = call.mock.calls.filter(([url]) => /\/(distribution|trends)\?/.test(url));
  expect(tails).toHaveLength(2);
  for (const [url, opts] of tails) {
    expect(new URL(url, location.origin).searchParams.get("experience")).toBe("12+");
    expect(opts).toEqual({ auth: true });
  }
});

it("allows another experience selection when the signed-in cohort has too few responses", async () => {
  catalogue({ status: "insufficient_data", access: { level: "full" } });
  await market(true);
  expect(screen.getByText(t.insufficient)).toBeVisible();
  expect(screen.getByRole("link", { name: t.allExperience })).toHaveAttribute(
    "href",
    "/salaries/product-design/tehran?experience=all&basis=nominal&pay=gross",
  );
  expect(call).toHaveBeenCalledTimes(3);
  expect(screen.queryByTestId("median-range")).toBeNull();
  expect(screen.queryByTestId("embed")).toBeNull();
});

it.each([
  [401, t.signin],
  [403, t.unlockBody],
  [429, t.viewLimit],
  [503, t.loadFailed],
] as const)(
  "does not turn a failed statistics read (%d) into a claim that the sample was too small",
  async (status, message) => {
    catalogue(null, status);
    await market(true);
    expect(screen.getByText(message)).toBeVisible();
    expect(screen.queryByText(t.insufficient)).toBeNull();
    expect(screen.queryByTestId("median-range")).toBeNull();
    expect(call).toHaveBeenCalledTimes(3);
  },
);

it("never connects a trend across a withheld season", () => {
  const labels = {
    caption: t.trend,
    real: t.real,
    nominal: t.nominal,
    gap: t.trendGap,
    basis: t.basis,
    table: t.tableCaption,
  };
  const { container, rerender } = render(<TrendChart real={points} nominal={points} labels={labels} locale="en" />);
  const paths = Array.from(container.querySelectorAll("path"));
  expect(paths).toHaveLength(2);
  for (const line of paths) {
    expect(line.getAttribute("d")?.match(/[ML]/g)).toEqual(["M", "M", "L"]);
  }
  rerender(<TrendChart real={[]} nominal={[]} labels={labels} locale="fa" />);
  expect(container.querySelector("circle")).toBeNull();
});

it("uses an authorized request for personal access and no role privileges when reading a public market", async () => {
  catalogue(detail);
  await loadSalary({ role: role.slug, location: city.id, auth: false });
  expect(call).toHaveBeenCalledTimes(3);
  expect(await loadAccess()).toMatchObject({ level: "full" });
  expect(call).toHaveBeenLastCalledWith("/v1/me/access", { auth: true });
});

it("keeps private pages out of indexing and describes public pages with a public range only", async () => {
  catalogue(summary);
  const meta = await salaryMetadata("en", role.slug, "tehran", false);
  expect(meta.title).toContain("Tehran");
  expect(meta.description).toContain(t.medianRange);
  expect(meta.alternates?.canonical).toBe("/salaries/product-design/tehran");
  call.mockClear();
  const signed = await salaryMetadata("fa", role.slug, "tehran", true);
  expect(signed.robots).toEqual({ index: false, follow: false });
  expect(signed.title).toContain(city.name_fa);
  expect(call.mock.calls.some(([url]) => url.startsWith("/v1/salaries"))).toBe(false);
  expect(await salaryMetadata("en", "missing", undefined, false)).toEqual({});
  await expect(resolve("missing", undefined)).rejects.toThrow("missing market");
  await expect(resolve(role.slug, "missing")).rejects.toThrow("missing market");
});

it("resolves known cities in both languages and never uses public structured data for a signed-in request", async () => {
  catalogue(summary);
  const resolved = await resolve(role.slug, "tehran");
  expect(resolved.name).toEqual({ fa: city.name_fa, en: city.name_en });
  await SalaryPageBody({
    role: role.slug,
    locale: "en",
    auth: true,
    search: { experience: ["12+"], pay: "gross", basis: "nominal" },
  });
  expect(call.mock.calls.some(([url]) => url.startsWith("/v1/salaries"))).toBe(false);
  call.mockClear();
  await SalaryPageBody({ role: role.slug, locale: "fa", auth: false });
  expect(call.mock.calls[2]![1]).toEqual({ tags: ["salaries"] });
});

it.each(["EUR", "USD"] as const)("keeps foreign pay in %s and converts minor units once", async (currency) => {
  catalogue({ ...summary, p50_range: { min: 200000, max: 300000, currency } });
  const view = await RemotePageBody({ locale: "en", auth: false, search: { currency: [currency] } });
  render(<UIProvider locale="en">{view}</UIProvider>);
  expect(screen.getByTestId("remote-figure")).toHaveTextContent("2,000 " + currency);
  expect(screen.getByTestId("remote-figure")).toHaveTextContent("3,000 " + currency);
  expect(screen.getByText(t.unlockBody)).toBeVisible();
  expect(call.mock.calls[1]![1]).toEqual({ tags: ["salaries"] });
});

it.each(["fa", "en"] as const)("retains the cents in a remote median in %s", async (locale) => {
  catalogue({ ...detail, percentiles: { p50: { amount: 250095, currency: "EUR" } } });
  const view = await RemotePageBody({ locale, auth: true, search: { role: role.slug, currency: "EUR" } });
  render(<UIProvider locale={locale}>{view}</UIProvider>);
  expect(screen.getByTestId("remote-figure")).toHaveTextContent(locale === "en" ? "2,500.95 EUR" : "۲٬۵۰۰٫۹۵ EUR");
});

it("shows a private remote median and its dated rate source without an unlock action", async () => {
  catalogue({
    ...detail,
    percentiles: { p50: { amount: 250000 } },
    toman_equivalent: { p50_toman: 100000, rate: 400, rate_date: "2026-02-12", source: "Local archive" },
  });
  const view = await RemotePageBody({ locale: "en", auth: true, search: { role: role.slug } });
  render(<UIProvider locale="en">{view}</UIProvider>);
  expect(screen.getByTestId("remote-figure")).toHaveTextContent("2,500 USD");
  expect(screen.getByText(/Local archive/)).toBeVisible();
  expect(screen.queryByText(t.unlockBody)).toBeNull();
  expect(call.mock.calls[1]![1]).toEqual({ auth: true });
});
