import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { PageHeader } from "@resana/ui/page-header";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ReportActions } from "@/components/employer/report-actions";
import { call, unwrap } from "@/lib/api";
import { digits, money, bandText } from "@/lib/format";

interface Cell {
  role: { title_fa: string; title_en: string };
  location: string;
  experience_band: string;
  status: string;
  level?: string;
  fallback_from?: string | null;
  p25?: number;
  p50?: number;
  p75?: number;
  n_bucket?: string;
  confidence?: string;
  currency?: string;
}
interface Report {
  id: string;
  paid_via: string | null;
  status: string;
  data_version: string;
  amount_irr: number;
  ready: boolean;
  error_code: string | null;
  online_expires_at: string | null;
  content?: { cells: Cell[]; summary: { numbers: number; fallbacks: number; empty: number } };
  checkout?: { note: string };
}

export default async function BenchmarkReportPage({ params }: { params: Promise<{ locale: string; id: string }> }) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("employer");
  const report = unwrap(await call<Report>(`/v1/employer/benchmark-reports/${encodeURIComponent(id)}`, { auth: true }));
  return (
    <div className="space-y-6">
      <PageHeader
        title={t("report")}
        description={<span className="num-latin">{report.id}</span>}
        meta={
          <Badge tone={report.status === "ready" ? "success" : report.status === "failed" ? "danger" : "info"}>
            {t(`reportStatus.${report.status}` as never)}
          </Badge>
        }
      />
      <p className="text-sm text-muted">
        {t("dataVersion")}: <span className="num-latin">{report.data_version}</span>
        {report.online_expires_at
          ? ` · ${t("onlineUntil")}: ${digits(report.online_expires_at.slice(0, 10), lang)}`
          : ""}
      </p>
      {report.status === "awaiting_payment" ? (
        <Alert tone="warning" role="status">
          {t("awaitingPayment")} {report.amount_irr ? `(${money(report.amount_irr, "IRR", lang)})` : ""}
        </Alert>
      ) : null}
      {report.status === "failed" ? (
        <Alert tone="danger" role="alert">
          {t("reportFailed")}
        </Alert>
      ) : null}
      <ReportActions
        id={report.id}
        ready={report.ready}
        annual={report.paid_via === "entitlement"}
        unpaid={report.status === "awaiting_payment"}
      />
      {report.content ? (
        <Table aria-label={t("report")}>
          <THead>
            <TR>
              <TH scope="col">{t("role")}</TH>
              <TH scope="col">{t("location")}</TH>
              <TH scope="col">P25</TH>
              <TH scope="col">P50</TH>
              <TH scope="col">P75</TH>
              <TH scope="col">n</TH>
            </TR>
          </THead>
          <TBody>
            {report.content.cells.map((c, i) => (
              <TR key={i}>
                <TD mobileLabel={t("role")}>{lang === "fa" ? c.role.title_fa : c.role.title_en}</TD>
                <TD mobileLabel={t("location")}>
                  {c.location}
                  {c.fallback_from ? ` ← ${c.level}` : ""}
                </TD>
                {c.status === "empty" ? (
                  <TD mobileLabel={null} colSpan={4} className="text-muted">
                    {t("empty")}
                  </TD>
                ) : (
                  <>
                    <TD mobileLabel="P25" className="tabular-nums">
                      {c.p25 ? money(c.p25, c.currency ?? "IRR", lang) : "—"}
                    </TD>
                    <TD mobileLabel="P50" className="tabular-nums font-semibold">
                      {c.p50 ? money(c.p50, c.currency ?? "IRR", lang) : "—"}
                    </TD>
                    <TD mobileLabel="P75" className="tabular-nums">
                      {c.p75 ? money(c.p75, c.currency ?? "IRR", lang) : "—"}
                    </TD>
                    <TD mobileLabel="n" className="tabular-nums">
                      {c.n_bucket ? bandText(c.n_bucket, lang) : "—"}
                    </TD>
                  </>
                )}
              </TR>
            ))}
          </TBody>
        </Table>
      ) : null}
    </div>
  );
}
