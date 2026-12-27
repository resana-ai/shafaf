import { cleanup, render, screen } from "@testing-library/react";
import { createTranslator } from "next-intl";
import { UIProvider } from "@resana/ui/provider";
import { afterEach, expect, it, vi } from "vitest";
import ComparePage from "@/app/[locale]/(account)/salaries/compare/page";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { money } from "@/lib/format";

const call = vi.hoisted(() => vi.fn());
const roles = ["backend", "frontend"].map((slug) => ({ slug, id: slug, title_fa: slug, title_en: slug }));
const location = { id: "city:shiraz", name_fa: "شیراز", name_en: "Shiraz" };
vi.mock("@/lib/api", () => ({ call }));
vi.mock("@/lib/data", () => ({ loadDirectory: async () => roles, loadLocations: async () => [location] }));
vi.mock("@/components/product-figure", () => ({ ProductFigure: () => null }));
let lang: "en" | "fa" = "en";
vi.mock("next-intl/server", () => ({
  setRequestLocale: (locale: "en" | "fa") => {
    lang = locale;
  },
  getTranslations: async (namespace: "salaries" | "common") =>
    createTranslator({ locale: lang, messages: lang === "en" ? en : fa, namespace }),
}));

afterEach(() => {
  cleanup();
  call.mockReset();
});

async function show(locale: "en" | "fa") {
  const searchParams = Promise.resolve({
    r1: "backend",
    r3: "frontend",
    l1: location.id,
    l3: location.id,
    basis: "nominal",
    pay: "gross",
  });
  const page = await ComparePage({ params: Promise.resolve({ locale }), searchParams });
  render(<UIProvider locale={locale}>{page}</UIProvider>);
}

it.each(["en", "fa"] as const)(
  "compares on one basis and shows sparse sample and date evidence in %s",
  async (locale) => {
    const messages = locale === "en" ? en : fa;
    const currency = locale === "en" ? "USD" : "IRR";
    const items = roles.map((role, i) => ({
      cell_key: role.slug,
      role,
      location,
      experience_band: "all",
      currency,
      basis: "nominal",
      pay: "gross",
      n_bucket: i ? "5-9" : "25-49",
      percentiles: { p50: { amount: 250000, currency } },
      latest_season: i ? null : { year: 1405, season: 2 },
      published_at: "2026-11-01T00:00:00Z",
    }));
    call.mockResolvedValueOnce({ ok: true, data: { items } });
    await show(locale);
    expect(call).toHaveBeenCalledWith("/v1/salaries/compare", {
      method: "POST",
      auth: true,
      body: {
        basis: "nominal",
        pay: "gross",
        cells: roles.map(({ slug }) => ({ role: slug, location: location.id, experience: "all" })),
      },
    });
    expect(screen.getByDisplayValue(messages.salaries.gross)).toHaveValue("gross");
    expect(screen.getByDisplayValue(messages.salaries.nominal)).toHaveValue("nominal");
    const table = screen.getByRole("table");
    expect(table).toHaveTextContent(locale === "en" ? "Shiraz" : "شیراز");
    expect(table).toHaveTextContent(messages.common.perMonth);
    expect(table).toHaveTextContent(money(250000, currency, locale));
    expect(table).toHaveTextContent(messages.salaries.smallSample);
    expect(table).toHaveTextContent(messages.salaries.unknownSeason);
    expect(table).toHaveTextContent(locale === "en" ? "Summer 1405" : "تابستان ۱۴۰۵");
    expect(table.querySelectorAll("time[datetime='2026-11-01T00:00:00Z']")).toHaveLength(2);
  },
);

it("labels the original choice number when an empty slot precedes a suppressed sample", async () => {
  call.mockResolvedValueOnce({ status: 422, ok: false, problem: { code: "cell_below_threshold", cell_index: 1 } });
  await show("en");
  expect(screen.getByText(/Choice 3 ·/)).toBeInTheDocument();
  expect(screen.getByText(en.salaries.compareBelow)).toBeInTheDocument();
  expect(screen.queryByRole("table")).toBeNull();
});
