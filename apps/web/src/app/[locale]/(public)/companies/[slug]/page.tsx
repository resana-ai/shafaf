import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { SectionTitle } from "@resana/ui/section-title";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { JsonLd } from "@/components/json-ld";
import { RatingBars, RatingValue, StarDistribution } from "@/components/rating";
import { SummaryReport } from "@/components/summary-report";
import { call } from "@/lib/api";
import { loadCompany, TAGS } from "@/lib/data";
import { digits, bandText } from "@/lib/format";
import type { Company } from "@/lib/types";

export const revalidate = 300;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const company = await loadCompany(slug);
  if (!company) return {};
  const t = await getTranslations({ locale, namespace: "company" });
  const name = locale === "fa" ? company.name_fa : (company.name_en ?? company.name_fa);
  const overall = typeof company.ratings?.overall === "number" ? company.ratings.overall : null;
  return {
    title: `${name} — ${t("title")}`,
    description:
      overall !== null
        ? `${t("rating")}: ${digits(overall.toFixed(1), locale === "fa" ? "fa" : "en")} · ${t("reviewCount")}: ${bandText(String(company.ratings?.review_count_bucket ?? ""), locale === "fa" ? "fa" : "en")}`
        : t("noRating"),
    alternates: { canonical: `/companies/${company.slug}` },
    openGraph: { title: name, type: "website" },
  };
}

interface Summary {
  available: boolean;
  generated_with_ai?: boolean;
  pros?: { text: string; citations: string[] }[];
  cons?: { text: string; citations: string[] }[];
}
interface Stats {
  available?: boolean;
  offer_rate_band?: string;
  median_duration_band?: string;
  difficulty?: number;
  common_stages?: string[];
  count_bucket?: string;
}

export default async function CompanyOverview({ params }: { params: Promise<{ locale: string; slug: string }> }) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const company = (await loadCompany(slug)) as Company | null;
  if (!company) notFound();
  const t = await getTranslations("company");
  const [summary, stats] = await Promise.all([
    // A cited review can be withdrawn at any time. Check visibility on every read.
    call<Summary>(`/v1/companies/${company.slug}/summary`, { revalidate: 0 }),
    call<Stats & Record<string, unknown>>(`/v1/companies/${company.slug}/interviews/stats`, {
      tags: [TAGS.company(company.slug)],
    }),
  ]);
  const overall = typeof company.ratings?.overall === "number" ? company.ratings.overall : null;
  const distribution = company.ratings?.distribution as Record<string, number> | undefined;
  const bucket = typeof company.ratings?.review_count_bucket === "string" ? company.ratings.review_count_bucket : null;
  const reviewCount = bucket ? Number.parseInt(bucket, 10) || 0 : 0;
  const sum = summary.data?.available ? summary.data : null;
  const timeliness = company.pay_timeliness;
  const base = process.env.APP_URL ?? "http://localhost:3600";
  return (
    <div className="space-y-8">
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@type": "Organization",
          name: company.name_en ?? company.name_fa,
          alternateName: company.name_fa,
          url: `${base}/companies/${company.slug}`,
          ...(company.website_domain ? { sameAs: [`https://${company.website_domain}`] } : {}),
          ...(overall !== null && reviewCount > 0
            ? {
                aggregateRating: {
                  "@type": "EmployerAggregateRating",
                  ratingValue: overall,
                  bestRating: 5,
                  worstRating: 1,
                  ratingCount: reviewCount,
                  itemReviewed: { "@type": "Organization", name: company.name_en ?? company.name_fa },
                },
              }
            : {}),
        }}
      />
      <section aria-labelledby="rating" className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <Card>
          <CardHeader>
            <CardTitle as="h2" id="rating">
              {t("rating")}
            </CardTitle>
            <CardDescription>
              {overall !== null ? <RatingValue value={overall} locale={lang} /> : t("noRating")}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {company.ratings ? <RatingBars ratings={company.ratings} locale={lang} /> : null}
            {distribution ? <StarDistribution distribution={distribution} locale={lang} /> : null}
          </CardContent>
        </Card>
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle as="h2">{t("payTimeliness")}</CardTitle>
            </CardHeader>
            <CardContent>
              {timeliness ? (
                <p className="space-y-1">
                  <Badge
                    tone={
                      timeliness.band === "on_time"
                        ? "success"
                        : timeliness.band === "often_late"
                          ? "danger"
                          : "warning"
                    }
                  >
                    {timeliness.band === "on_time"
                      ? t("onTime")
                      : timeliness.band === "often_late"
                        ? t("oftenLate")
                        : t("sometimesLate")}
                  </Badge>
                  <span className="block text-sm text-muted">
                    {t("fromReports", { n: bandText(timeliness.reports_bucket, lang) })}
                  </span>
                </p>
              ) : (
                <p className="text-sm text-muted">{t("timelinessUnavailable")}</p>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle as="h2">{t("stats")}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-1 text-sm">
              {stats.data?.available === false || !stats.data ? (
                <p className="text-muted">{t("statsUnavailable")}</p>
              ) : (
                <dl className="grid grid-cols-2 gap-y-1">
                  {stats.data.offer_rate_band ? (
                    <>
                      <dt className="text-muted">{t("offerRate")}</dt>
                      <dd>{bandText(stats.data.offer_rate_band, lang)}</dd>
                    </>
                  ) : null}
                  {stats.data.median_duration_band ? (
                    <>
                      <dt className="text-muted">{t("duration")}</dt>
                      <dd>{bandText(stats.data.median_duration_band, lang)}</dd>
                    </>
                  ) : null}
                  {stats.data.difficulty ? (
                    <>
                      <dt className="text-muted">{t("difficulty")}</dt>
                      <dd className="tabular-nums">
                        {digits(stats.data.difficulty, lang)} / {digits(5, lang)}
                      </dd>
                    </>
                  ) : null}
                </dl>
              )}
              <AppLink href={`/companies/${company.slug}/interviews`} className="underline">
                {t("interviews")}
              </AppLink>
            </CardContent>
          </Card>
        </div>
      </section>

      <section aria-labelledby="summary" className="space-y-3">
        <SectionTitle id="summary" className="text-xl font-bold">
          {t("summary")}
        </SectionTitle>
        {sum ? (
          <SummaryReport key={company.slug} slug={company.slug}>
            <Alert tone="ai">{sum.generated_with_ai ? t("summaryAi") : t("summaryRules")}</Alert>
            <div className="grid gap-4 md:grid-cols-2">
              {(["pros", "cons"] as const).map((kind) => (
                <Card key={kind}>
                  <CardHeader>
                    <CardTitle as="h3">{kind === "pros" ? t("pros") : t("cons")}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ul className="space-y-3 text-sm">
                      {(sum[kind] ?? []).map((item) => (
                        <li key={item.text}>
                          <p>{item.text}</p>
                          <p className="text-xs text-muted">
                            {t("cites")}:{" "}
                            {item.citations.map((id, i) => (
                              <span key={id}>
                                {i ? "، " : ""}
                                <AppLink href={`/reviews/${id}`} className="underline">
                                  {digits(i + 1, lang)}
                                </AppLink>
                              </span>
                            ))}
                          </p>
                        </li>
                      ))}
                    </ul>
                  </CardContent>
                </Card>
              ))}
            </div>
          </SummaryReport>
        ) : (
          <p className="text-sm text-muted">{reviewCount >= 5 ? t("summaryPending") : t("summaryNeeds")}</p>
        )}
      </section>
    </div>
  );
}
