import { Button } from "@resana/ui/button";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Download } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { call, unwrap } from "@/lib/api";
import { employerPage } from "@/lib/employer";
import { day, digits } from "@/lib/format";

interface Stats {
  range: { from: string; to: string };
  views_total: number;
  views_by_day: { day: string; views: number }[];
  review_count: number | null;
  reply_count: number | null;
  reply_rate: number | null;
  median_reply_hours: number | null;
}

export default async function EmployerStats({ params }: { params: Promise<{ locale: string; company: string }> }) {
  const { locale, company } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("employer");
  const { page } = await employerPage(company);
  const stats = unwrap(await call<Stats>(`/v1/employer/companies/${page.id}/stats`, { auth: true }));
  const max = Math.max(1, ...stats.views_by_day.map((d) => d.views));
  // one column per day of the period, so quiet days stay visible as gaps
  const at = (value: string) => Math.round((Date.parse(value) - Date.parse(stats.range.from)) / 86_400_000);
  const days = Math.max(30, at(stats.range.to) + 1);
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted">
          {stats ? `${day(stats.range.from, lang)} ${lang === "fa" ? "تا" : "to"} ${day(stats.range.to, lang)}` : ""}
        </p>
        {page.role === "owner" ? (
          <Button asChild variant="secondary" size="sm">
            <a href={`/api/bff/employer/companies/${page.id}/stats/export?format=csv`} download>
              <Download aria-hidden className="size-4" />
              {t("exportCsv")}
            </a>
          </Button>
        ) : null}
      </div>
      {stats.views_by_day.length ? (
        <figure className="space-y-2">
          <svg
            viewBox={`0 0 ${days * 12} 100`}
            role="img"
            aria-label={t("views")}
            className="h-40 w-full border-b border-border text-brand"
            preserveAspectRatio="none"
            style={{ direction: "ltr" }}
          >
            {stats.views_by_day.map((d) => (
              <rect
                key={d.day}
                x={at(d.day) * 12 + 1}
                y={100 - (d.views / max) * 96}
                width={10}
                height={(d.views / max) * 96}
                fill="currentColor"
              />
            ))}
          </svg>
          <Table aria-label={t("views")}>
            <THead>
              <TR>
                <TH scope="col">{t("day")}</TH>
                <TH scope="col">{t("views")}</TH>
              </TR>
            </THead>
            <TBody>
              {stats.views_by_day.slice(-14).map((d) => (
                <TR key={d.day}>
                  <TD>{day(d.day, lang)}</TD>
                  <TD className="tabular-nums">{digits(d.views, lang)}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </figure>
      ) : (
        <p className="text-muted">{t("noStats")}</p>
      )}
      <p className="text-xs text-muted">{t("statsNote")}</p>
    </div>
  );
}
