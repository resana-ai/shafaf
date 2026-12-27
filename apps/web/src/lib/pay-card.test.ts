import { expect, it } from "vitest";
import { cardCode, cardPath, payCard } from "./pay-card";
import type { SalaryCell } from "./types";

const cell = {
  status: "ok",
  level: "province",
  fallback_from: "city:shiraz",
  location: { id: "province:fars", name_fa: "فارس", name_en: "Fars" },
  basis: "real",
  pay: "net",
  currency: "IRR",
  n_bucket: "25-49",
  published_at: "2026-11-30T10:00:00Z",
  p50_range: { min: 400_000_000, max: 500_000_000, currency: "IRR" },
  access: { level: "public", unlock_until: null },
} as unknown as SalaryCell;
const base = {
  title: "Frontend <Developer>",
  place: "Shiraz",
  link: "https://shafaf.test/en/salaries/x",
  locale: "en",
  theme: "dark",
} as const;

it("names the place the figure is really about, with sample size and date", () => {
  const html = payCard({ ...base, cell });
  expect(html).toContain("40,000,000 – 50,000,000 toman");
  expect(html).toContain("<span>Fars</span>");
  expect(html).not.toContain("Shiraz");
  expect(html).toContain("25 to 49");
  expect(html).toMatch(/Published: .*\d/);
  expect(html).not.toContain("<script");
  expect(html).toContain("Frontend &#60;Developer&#62;");
});

it("says so when there is too little data, and never shows a number", () => {
  const html = payCard({ ...base, cell: null });
  expect(html).toContain("not enough data");
  expect(html).toContain("Shiraz");
  expect(html).not.toContain("toman");
});

it("writes Persian right to left with Persian digits", () => {
  const html = payCard({ ...base, locale: "fa", title: "توسعه‌دهنده", cell });
  expect(html).toContain('dir="rtl"');
  expect(html).toContain("۲۵ تا ۴۹");
});

it("gives a code that cannot break out of its attributes", () => {
  expect(cardPath("en", "frontend-developer", "")).toBe("/en/embed/salaries/frontend-developer/iran");
  expect(cardCode("https://shafaf.test", "/embed/a", 'a" onload="x')).not.toContain('" onload="');
});

it("shows only the public range, whatever else a cell holds", () => {
  const full = {
    ...cell,
    percentiles: {
      p25: { amount: 311_000_000, currency: "IRR" },
      p50: { amount: 433_000_000, currency: "IRR" },
      p75: { amount: 577_000_000, currency: "IRR" },
    },
    companies_bucket: "5-9",
  } as unknown as SalaryCell;
  const html = payCard({ ...base, cell: full });
  expect(html).toBe(payCard({ ...base, cell }));
  // a cell without the public range has no figure to show
  const bare = payCard({ ...base, cell: { ...full, p50_range: undefined } as unknown as SalaryCell });
  expect(bare).toContain("not enough data");
  expect(bare).not.toMatch(/31,1|43,3|57,7|toman/);
});
