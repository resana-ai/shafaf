import { ProductFigure } from "@/components/product-figure";
import { listQuery, ListFilters } from "@/components/list-filters-server";
import { PageHeader } from "@resana/ui/page-header";
import { CompanyPager, type CompanyCursors } from "@/components/company-pager";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { IndustryTile } from "@/components/industry-tile";
import { AppLink } from "@/components/app-link";
import { SuggestCompany } from "@/components/forms/suggest-company";
import { RatingValue } from "@/components/rating";
import { param } from "@/components/notice";
import { call, unwrap } from "@/lib/api";
import { loadLocations, TAGS } from "@/lib/data";
import { bandText } from "@/lib/format";
import type { Company, Page } from "@/lib/types";

type S = Promise<Record<string, string | string[] | undefined>>;
export const revalidate = 300;

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("company");
  return { title: t("list"), alternates: { canonical: "/companies" } };
}

const INDUSTRIES = [
  "software",
  "ecommerce",
  "fintech",
  "banking",
  "retail",
  "manufacturing",
  "telecom",
  "health",
  "education",
  "media",
  "logistics",
  "energy",
  "construction",
  "consulting",
  "other",
];

export default async function CompaniesPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: S;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const sp = await searchParams;
  const t = await getTranslations("company");
  const ti = await getTranslations("industries");
  const q = (param(sp, "q") ?? param(sp, "suggest"))?.trim().slice(0, 80);
  const cursor = param(sp, "cursor");
  const picked = listQuery(sp, ["q", "industry", "size", "city", "rated"]) as Record<string, string>;
  if (q) picked.q = q;
  const query = new URLSearchParams({ limit: "24", ...picked });
  if (cursor) query.set("cursor", cursor);
  const r = await call<Page<Company> & CompanyCursors & { total: number }>(`/v1/companies?${query}`, {
    tags: [TAGS.companies],
  });
  const page = unwrap(r);
  const fa = lang === "fa";
  const cities = (await loadLocations()).filter((l) => l.id.startsWith("city:"));
  return (
    <div className="space-y-6">
      <div className="workspace-intro section-intro">
        <PageHeader title={t("list")} description={t("listLead")} />
        <ProductFigure panel links={["/salaries", "/calculator"]} />
      </div>
      <ListFilters
        fa={fa}
        title={fa ? "جست‌وجوی شرکت" : "Find a company"}
        search={t("searchCompany")}
        selects={[
          {
            name: "industry",
            label: t("industry"),
            options: INDUSTRIES.map((i) => ({ value: i, label: ti(i as never) })),
          },
          {
            name: "size",
            label: fa ? "اندازه شرکت" : "Company size",
            options: ["1-9", "10-19", "20-49", "50-199", "200-999", "1000+"].map((v) => ({
              value: v,
              label: bandText(v, lang),
            })),
          },
          {
            name: "city",
            label: fa ? "شهر" : "City",
            options: cities.map((c) => ({ value: c.id.replace("city:", ""), label: fa ? c.name_fa : c.name_en })),
          },
          {
            name: "rated",
            label: fa ? "امتیاز کارکنان" : "Employee rating",
            options: [
              { value: "true", label: fa ? "دارای امتیاز" : "Rated" },
              { value: "false", label: fa ? "بدون امتیاز" : "Unrated" },
            ],
          },
        ]}
        total={page.total}
      >
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {page.items.map((c) => (
            <li key={c.id}>
              <AppLink
                href={`/companies/${c.slug}`}
                className="flex h-full items-start gap-3 rounded-lg border border-border bg-surface p-4 transition hover:border-brand"
              >
                <IndustryTile industry={c.industry ?? null} />
                <span className="flex min-w-0 grow flex-col gap-1">
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="font-semibold">{lang === "fa" ? c.name_fa : (c.name_en ?? c.name_fa)}</span>
                    {typeof c.ratings?.overall === "number" ? (
                      <RatingValue value={c.ratings.overall} locale={lang} />
                    ) : null}
                  </span>
                  <span className="text-sm text-muted">
                    {[c.industry ? ti(c.industry as never) : null, c.size_band ? bandText(c.size_band, lang) : null]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                  {c.ratings?.review_count_bucket ? (
                    <span className="text-xs text-muted">
                      {t("reviewCount")}: {bandText(String(c.ratings.review_count_bucket), lang)}
                    </span>
                  ) : null}
                </span>
              </AppLink>
            </li>
          ))}
        </ul>
      </ListFilters>
      {!page.total && q ? (
        <div className="space-y-4">
          <p>{t("noCompanies")}</p>
          <SuggestCompany key={q} initialName={q} />
        </div>
      ) : null}
      <CompanyPager locale={lang} filters={picked} page={page} />
      {page.items.length ? (
        <details className="text-sm">
          <summary className="cursor-pointer underline">{t("suggest")}</summary>
          <div className="mt-3">
            <SuggestCompany initialName="" />
          </div>
        </details>
      ) : null}
    </div>
  );
}
