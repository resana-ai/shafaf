import { FilePlus2 } from "lucide-react";
import { ProductFigure } from "@/components/product-figure";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { ResultFilters } from "@/components/result-filters";
import { TD, TH, THead, TR } from "@resana/ui/table";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { call, unwrap } from "@/lib/api";
import { digits } from "@/lib/format";
import { requireSession } from "@/lib/session";

interface Report {
  id: string;
  status: string;
  data_version: string;
  amount_irr: number;
  online_expires_at: string | null;
  spec: { roles: string[]; locations: string[] };
}

export default async function BenchmarksPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("employer");
  const session = await requireSession();
  if (!session.org)
    return (
      <Alert tone="warning" role="status">
        {t("noOrg")}
      </Alert>
    );
  const fa = lang === "fa";
  const reports = unwrap(await call<{ items: Report[] }>("/v1/employer/benchmark-reports", { auth: true })).items;
  return (
    <div className="space-y-6">
      <div className="workspace-intro section-intro">
        <PageHeader
          title={t("benchmarks")}
          description={t("benchmarksLead")}
          actions={
            <Button asChild>
              <AppLink href="/employer/benchmarks/new">
                <FilePlus2 aria-hidden /> {t("newReport")}
              </AppLink>
            </Button>
          }
        />
        <ProductFigure panel links={["/employer", "/employer/benchmarks/new"]} />
      </div>
      {reports.length ? (
        <ResultFilters
          fa={fa}
          title={fa ? "گزارش‌های حقوق" : "Salary reports"}
          search={fa ? "شناسه، نقش یا مکان" : "Report, role or location"}
          labels={[t("status"), t("dataVersion"), fa ? "نقش" : "Role", fa ? "مکان" : "Location"]}
          maximum={fa ? "حداکثر هزینه به تومان" : "Max fee (toman)"}
          order={fa ? ["کمترین هزینه", "بیشترین هزینه"] : ["Lowest fee", "Highest fee"]}
          rows={reports.map((r) => ({
            text: r.id,
            amount: r.amount_irr / 10,
            facets: [t(`reportStatus.${r.status}` as never), r.data_version, r.spec.roles, r.spec.locations],
          }))}
          header={
            <THead>
              <TR>
                <TH scope="col">{t("report")}</TH>
                <TH scope="col">{t("roles")}</TH>
                <TH scope="col">{t("dataVersion")}</TH>
                <TH scope="col">{t("status")}</TH>
              </TR>
            </THead>
          }
        >
          {reports.map((r) => (
            <TR key={r.id}>
              <TD>
                <AppLink href={`/employer/benchmarks/${r.id}`} className="underline num-latin">
                  {r.id}
                </AppLink>
              </TD>
              <TD>
                {digits(r.spec.roles.length, lang)} × {digits(r.spec.locations.length, lang)}
              </TD>
              <TD>
                <span className="num-latin">{r.data_version}</span>
              </TD>
              <TD>
                <Badge tone={r.status === "ready" ? "success" : r.status === "failed" ? "danger" : "info"}>
                  {t(`reportStatus.${r.status}` as never)}
                </Badge>
              </TD>
            </TR>
          ))}
        </ResultFilters>
      ) : (
        <EmptyState
          compact
          product="shafaf"
          title={t("noReports")}
          description={t("noReportsHelp")}
          steps={[t("reportStep1"), t("reportStep2"), t("reportStep3")]}
          locale={lang}
          actions={
            <Button asChild>
              <AppLink href="/employer/benchmarks/new">
                <FilePlus2 aria-hidden /> {t("newReport")}
              </AppLink>
            </Button>
          }
        />
      )}
    </div>
  );
}
