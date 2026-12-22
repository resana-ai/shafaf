import { PenLine, UsersRound } from "lucide-react";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { IndustryTile } from "@/components/industry-tile";
import { AppLink } from "@/components/app-link";
import { CompanyTabs } from "@/components/company-tabs";
import { RatingValue } from "@/components/rating";
import { loadCompany } from "@/lib/data";
import { bandText } from "@/lib/format";

export default async function CompanyLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const company = await loadCompany(slug);
  if (!company) notFound();
  const t = await getTranslations("company");
  const ti = await getTranslations("industries");
  const overall = typeof company.ratings?.overall === "number" ? company.ratings.overall : null;
  const count = typeof company.ratings?.review_count_bucket === "string" ? company.ratings.review_count_bucket : null;
  const industry = company.industry
    ? (() => {
        try {
          return ti(company.industry as never);
        } catch {
          return company.industry;
        }
      })()
    : null;
  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex min-w-0 items-start gap-3 sm:gap-4">
          <IndustryTile industry={company.industry ?? null} large />
          <div className="min-w-0 space-y-2 wrap-anywhere">
            <h1 className="text-2xl leading-tight font-bold sm:text-3xl ltr:tracking-tight">
              {lang === "fa" ? company.name_fa : (company.name_en ?? company.name_fa)}
            </h1>
            <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
              {industry ? <span>{industry}</span> : null}
              {company.size_band ? <span>· {bandText(company.size_band, lang)}</span> : null}
              {company.website_domain ? <span dir="ltr">· {company.website_domain}</span> : null}
              {company.claimed ? <Badge tone="success">{t("claimed")}</Badge> : null}
            </p>
            <p className="flex items-center gap-3">
              {overall !== null ? (
                <RatingValue value={overall} locale={lang} size="lg" />
              ) : (
                <span className="text-sm text-muted">{t("noRating")}</span>
              )}
              {count ? (
                <span className="text-sm text-muted">
                  {t("reviewCount")}: {bandText(count, lang)}
                </span>
              ) : null}
            </p>
          </div>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:justify-end [&_a]:min-h-11 [&_a]:h-auto [&_a]:whitespace-normal [&_a]:py-2">
          <Button asChild>
            <AppLink href={`/contribute/review?company=${company.slug}`}>
              <PenLine aria-hidden /> {t("writeReview")}
            </AppLink>
          </Button>
          <Button asChild variant="secondary">
            <AppLink href={`/contribute/interview?company=${company.slug}`}>
              <UsersRound aria-hidden /> {t("shareInterview")}
            </AppLink>
          </Button>
        </div>
      </header>
      <CompanyTabs slug={company.slug} />
      {children}
      {!company.claimed ? (
        <p className="text-sm text-muted">
          <AppLink href={`/employer/claim?company=${company.slug}`} className="underline">
            {t("claim")}
          </AppLink>
        </p>
      ) : null}
    </div>
  );
}
