import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { call, unwrap } from "@/lib/api";
import { loadCompany, TAGS } from "@/lib/data";
import { range, salaryPath, bandText } from "@/lib/format";

export const revalidate = 600;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const company = await loadCompany(slug);
  const t = await getTranslations({ locale, namespace: "company" });
  const name = company ? (locale === "fa" ? company.name_fa : (company.name_en ?? company.name_fa)) : "";
  return { title: `${t("salaries")} — ${name}`, alternates: { canonical: `/companies/${slug}/salaries` } };
}

interface Item {
  role: { slug: string; title_fa: string; title_en?: string } | null;
  p50_range: { min: number; max: number; currency: string };
  n_bucket: string;
  confidence: string;
}
interface Body {
  items: Item[];
  fallback: { level: string; industry: string; size_band: string | null; cities: string[] } | null;
}

/** Salaries of one company: only cells above the company threshold (five people, fifty employees); otherwise the wider level. */
export default async function CompanySalaries({ params }: { params: Promise<{ locale: string; slug: string }> }) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const company = await loadCompany(slug);
  if (!company) notFound();
  const t = await getTranslations("salaries");
  const tc = await getTranslations("company");
  const r = await call<Body>(`/v1/companies/${company.slug}/salaries`, { tags: [TAGS.company(company.slug)] });
  const body = unwrap(r);
  return (
    <div className="space-y-4">
      <Alert tone="info">{tc("salariesNote")}</Alert>
      {body.items.length ? (
        <Table aria-label={t("companies")}>
          <THead>
            <TR>
              <TH scope="col">{tc("role")}</TH>
              <TH scope="col">{t("medianRange")}</TH>
              <TH scope="col">{t("n")}</TH>
              <TH scope="col">{t("confidenceLabel")}</TH>
            </TR>
          </THead>
          <TBody>
            {body.items.map((item) => (
              <TR key={item.role?.slug}>
                <TD mobileLabel={tc("role")}>
                  {item.role ? (
                    <AppLink href={salaryPath(item.role.slug)} className="underline">
                      {lang === "fa" ? item.role.title_fa : item.role.title_en || item.role.title_fa}
                    </AppLink>
                  ) : (
                    "—"
                  )}
                </TD>
                <TD mobileLabel={t("medianRange")} className="tabular-nums">
                  {range(item.p50_range.min, item.p50_range.max, item.p50_range.currency, lang)}
                </TD>
                <TD mobileLabel={t("n")} className="tabular-nums">
                  {bandText(item.n_bucket, lang)}
                </TD>
                <TD mobileLabel={t("confidenceLabel")}>{t(`confidence.${item.confidence}` as never)}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle as="h2">{t("companies")}</CardTitle>
            <CardDescription>{t("companiesFallback")}</CardDescription>
          </CardHeader>
          <CardContent>
            {body.fallback ? (
              <p className="text-sm text-muted">
                {[body.fallback.industry, body.fallback.size_band, ...body.fallback.cities].filter(Boolean).join(" · ")}
              </p>
            ) : (
              <EmptyState compact product="shafaf" title={t("insufficient")} description={t("insufficientBody")} />
            )}
            <p className="mt-2">
              <AppLink href="/salaries" className="underline">
                {t("title")}
              </AppLink>
            </p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
