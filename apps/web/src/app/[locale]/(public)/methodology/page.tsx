import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import type { Metadata } from "next";
import { connection } from "next/server";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { call } from "@/lib/api";
import { loadMethodology, TAGS } from "@/lib/data";
import { digits, toman } from "@/lib/format";

export const revalidate = 600;

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("methodology");
  return { title: t("title"), alternates: { canonical: "/methodology" } };
}

interface Rules {
  items: {
    year: number;
    version: string;
    pack_version?: string;
    source_ref: string;
    effective_from: string;
    reviewed?: boolean;
  }[];
}

export default async function MethodologyPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("methodology");
  // Thresholds come from the live service. Wait for a request before resolving cached public data.
  await connection();
  const m = await loadMethodology();
  const rules = await call<Rules>("/v1/reference/payroll-rules", { tags: [TAGS.salaries] });
  const fx = await call<{ rate: number; date: string; source: string; kind: string; pair: string }>(
    "/v1/reference/fx-rates?pair=USD/IRR",
    { tags: [TAGS.salaries] },
  );
  return (
    <div className="space-y-8">
      <PageHeader title={t("title")} description={t("lead")} />
      <section aria-labelledby="th" className="space-y-3">
        <SectionTitle id="th" className="text-xl font-bold">
          {t("thresholds")}
        </SectionTitle>
        <Table aria-label={t("thresholds")}>
          <THead>
            <TR>
              <TH scope="col">{t("rule")}</TH>
              <TH scope="col">{t("value")}</TH>
            </TR>
          </THead>
          <TBody>
            {Object.entries(m.thresholds).map(([key, value]) => (
              <TR key={key}>
                <TD>{t(`t.${key}` as never)}</TD>
                <TD className="tabular-nums">{digits(value, lang)}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
        <p className="text-sm text-muted">{t("floorNote")}</p>
      </section>
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle as="h2">{t("rounding")}</CardTitle>
          </CardHeader>
          <CardContent>{m.rounding}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle as="h2">{t("publication")}</CardTitle>
          </CardHeader>
          <CardContent>{m.publication}</CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle as="h2">{t("dataVersion")}</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="num-latin">{m.data_version ?? "—"}</p>
            <p className="text-sm text-muted">
              {t("cpiBase")}: {digits(m.cpi_base_month ?? "—", lang)} · {t("latestIndex")}:{" "}
              {digits(m.latest_price_index_month ?? "—", lang)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle as="h2">{t("sources")}</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="list-disc ps-5 text-sm">
              {Object.entries(m.sources).map(([k, v]) => (
                <li key={k}>
                  <strong>{k}:</strong> {v}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
      <section aria-labelledby="pr" className="space-y-3">
        <SectionTitle id="pr" className="text-xl font-bold">
          {t("payroll")}
        </SectionTitle>
        {rules.data?.items.length ? (
          <Table aria-label={t("payroll")}>
            <THead>
              <TR>
                <TH scope="col">{t("year")}</TH>
                <TH scope="col">{t("version")}</TH>
                <TH scope="col">{t("source")}</TH>
                <TH scope="col">{t("effective")}</TH>
              </TR>
            </THead>
            <TBody>
              {rules.data.items.map((r) => (
                <TR key={`${r.year}-${r.version}`}>
                  <TD mobileLabel={t("year")} className="tabular-nums">
                    {digits(r.year, lang)}
                  </TD>
                  <TD mobileLabel={t("version")}>
                    <span className="num-latin">{r.version}</span>
                  </TD>
                  <TD mobileLabel={t("source")}>{r.source_ref}</TD>
                  <TD mobileLabel={t("effective")}>{digits(r.effective_from, lang)}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        ) : (
          <p className="text-sm text-muted">{t("noRules")}</p>
        )}
        {fx.data ? (
          <p className="text-sm text-muted">
            {t("fxNote", { rate: toman(fx.data.rate, lang), date: digits(fx.data.date, lang), source: fx.data.source })}
          </p>
        ) : null}
      </section>
    </div>
  );
}
