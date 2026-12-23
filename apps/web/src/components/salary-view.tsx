import { LogIn } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { ColumnChart } from "@resana/ui/chart";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { Stat } from "@resana/ui/stat";
import { getTranslations } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { EmbedCode } from "@/components/embed-code";
import { SignInHere } from "@/components/sign-in-here";
import { TrendChart } from "@/components/trend-chart";
import { digits, EXPERIENCE_BANDS, millions, range, monthLabel, salaryPath, toman, bandText } from "@/lib/format";
import type { Role, SalaryCell } from "@/lib/types";
import { loadSalary, type SalaryQuery } from "@/lib/salary";

const LEVEL: Record<string, string> = { city: "city", province: "province", country: "country", remote: "remote" };

/** One salary cell: a rounded median band for everyone, the full picture after one valid contribution. */
export async function SalaryView({
  role,
  location,
  locationName,
  cityNames,
  locale,
  auth,
  experience = "all",
  basis = "real",
  pay = "net",
}: {
  role: Role;
  location: string;
  locationName: string;
  cityNames?: Record<string, string>;
  locale: "fa" | "en";
  auth: boolean;
  experience?: string;
  basis?: "real" | "nominal";
  pay?: "net" | "gross";
}) {
  const t = await getTranslations("salaries");
  const tc = await getTranslations("common");
  const query: SalaryQuery = { role: role.slug, location, experience, basis, pay, auth };
  const data = await loadSalary(query);
  const title = locale === "fa" ? role.title_fa : role.title_en;
  const cell = data.cell as SalaryCell;
  const ok = data.status === 200 && cell.status === "ok";
  const hasAccess = auth && data.status === 200 && cell.access?.level === "full";
  const full = ok && hasAccess;
  const base = salaryPath(role.slug, location);
  const filtered = (overrides: Partial<Pick<SalaryQuery, "experience" | "basis" | "pay">> = {}, path = base) =>
    `${path}?${new URLSearchParams({ experience, basis, pay, ...overrides })}`;
  const returnTo = `${locale === "en" ? "/en" : ""}${filtered()}`;
  const crumbs = [
    { label: t("title"), href: "/salaries" },
    { label: title, href: salaryPath(role.slug) },
  ];
  const percentiles = full ? cell.percentiles : null;
  const unlockHref = `/contribute/salary?role=${role.slug}&location=${encodeURIComponent(location)}`;
  return (
    <div className="space-y-6">
      <PageHeader
        title={`${title} · ${locationName}`}
        description={t("lead")}
        breadcrumbs={crumbs}
        renderLink={(crumb, children) => <AppLink href={crumb.href}>{children}</AppLink>}
      />

      {data.status !== 200 ? (
        <Alert tone="warning">
          {data.status === 401 ? (
            <SignInHere returnTo={returnTo} className="underline">
              {t("signin")}
            </SignInHere>
          ) : data.locked ? (
            t("unlockBody")
          ) : data.status === 429 ? (
            t("viewLimit")
          ) : (
            t("loadFailed")
          )}
        </Alert>
      ) : !ok ? (
        <Card>
          <CardHeader>
            <CardTitle as="h2">{t("insufficient")}</CardTitle>
            <CardDescription>{t("insufficientBody")}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-3">
            <Button asChild>
              <AppLink href={unlockHref}>{t("sharePay")}</AppLink>
            </Button>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle as="h2">{full ? t("p50") : t("medianRange")}</CardTitle>
            <CardDescription>
              {basis === "real" ? t("real") : t("nominal")} · {pay === "net" ? t("net") : t("gross")}
              {cell.cpi_base_month ? ` · ${t("cpiBase")}: ${monthLabel(cell.cpi_base_month, locale)}` : ""}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {cell.fallback_from ? (
              <Alert tone="info">
                {t("fallbackNote", { place: locationName })}{" "}
                {t("fallback", { level: t(`level.${LEVEL[cell.level] ?? "country"}`) })}
              </Alert>
            ) : null}
            {full && percentiles ? (
              <div className="grid gap-4 sm:grid-cols-3">
                <Stat label={t("p25")} value={toman(percentiles.p25?.amount, locale)} unit={tc("toman")} />
                <Stat label={t("p50")} value={toman(percentiles.p50?.amount, locale)} unit={tc("toman")} />
                <Stat label={t("p75")} value={toman(percentiles.p75?.amount, locale)} unit={tc("toman")} />
              </div>
            ) : cell.p50_range ? (
              <p className="text-3xl font-bold tabular-nums" data-testid="median-range">
                {range(cell.p50_range.min, cell.p50_range.max, cell.p50_range.currency, locale)}
                <span className="ms-2 text-base font-normal text-muted">{tc("perMonth")}</span>
              </p>
            ) : null}
            <dl className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted">
              <div className="flex gap-1.5">
                <dt>{t("n")}:</dt>
                <dd className="font-medium text-fg tabular-nums">
                  {cell.n_bucket ? bandText(cell.n_bucket, locale) : "—"}
                </dd>
              </div>
              {cell.confidence ? (
                <div className="flex gap-1.5">
                  <dt>{t("confidenceLabel")}:</dt>
                  <dd>
                    <Badge
                      tone={cell.confidence === "high" ? "success" : cell.confidence === "medium" ? "info" : "warning"}
                    >
                      {t(`confidence.${cell.confidence}`)}
                    </Badge>
                  </dd>
                </div>
              ) : null}
              {full && cell.access.daily_views_remaining !== undefined && cell.access.daily_views_remaining !== null ? (
                <div className="flex gap-1.5">
                  <dt>{t("viewsLeft")}:</dt>
                  <dd className="font-medium text-fg tabular-nums">
                    {digits(cell.access.daily_views_remaining, locale)}
                  </dd>
                </div>
              ) : null}
            </dl>
            {!full ? (
              <Alert tone="ai" title={t("unlock")}>
                <p>{t("unlockBody")}</p>
                <div className="mt-3 flex flex-wrap gap-3">
                  <Button asChild size="sm">
                    <AppLink href={unlockHref}>{t("sharePay")}</AppLink>
                  </Button>
                  {!auth ? (
                    <Button asChild size="sm" variant="ghost">
                      <SignInHere returnTo={returnTo}>
                        <LogIn aria-hidden /> {t("signin")}
                      </SignInHere>
                    </Button>
                  ) : null}
                </div>
              </Alert>
            ) : null}
          </CardContent>
        </Card>
      )}

      {hasAccess ? (
        <>
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t("experience")}>
            {["all", ...EXPERIENCE_BANDS].map((band) => (
              <Button key={band} asChild size="sm" variant={band === experience ? "primary" : "secondary"}>
                <AppLink href={filtered({ experience: band })} aria-current={band === experience ? "true" : undefined}>
                  {band === "all" ? t("allExperience") : `${bandText(band, locale)} ${t("years")}`}
                </AppLink>
              </Button>
            ))}
            <span className="mx-2 text-muted" aria-hidden>
              |
            </span>
            <Button asChild size="sm" variant={basis === "real" ? "primary" : "secondary"}>
              <AppLink href={filtered({ basis: "real" })} aria-current={basis === "real" ? "true" : undefined}>
                {t("real")}
              </AppLink>
            </Button>
            <Button asChild size="sm" variant={basis === "nominal" ? "primary" : "secondary"}>
              <AppLink href={filtered({ basis: "nominal" })} aria-current={basis === "nominal" ? "true" : undefined}>
                {t("nominal")}
              </AppLink>
            </Button>
            <Button asChild size="sm" variant={pay === "net" ? "primary" : "secondary"}>
              <AppLink href={filtered({ pay: "net" })} aria-current={pay === "net" ? "true" : undefined}>
                {t("net")}
              </AppLink>
            </Button>
            <Button asChild size="sm" variant={pay === "gross" ? "primary" : "secondary"}>
              <AppLink href={filtered({ pay: "gross" })} aria-current={pay === "gross" ? "true" : undefined}>
                {t("gross")}
              </AppLink>
            </Button>
          </div>

          {data.trends ? (
            <Card>
              <CardHeader>
                <CardTitle as="h2">{t("trend")}</CardTitle>
                <CardDescription>
                  {t("annualRaise")}: {locale === "fa" ? "فروردین" : "Farvardin"}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <TrendChart
                  real={data.trends.series.real}
                  nominal={data.trends.series.nominal}
                  locale={locale}
                  labels={{
                    caption: t("trend"),
                    real: t("real"),
                    nominal: t("nominal"),
                    gap: t("trendGap"),
                    basis: t("tableCaption"),
                    table: t("tableCaption"),
                  }}
                />
              </CardContent>
            </Card>
          ) : null}

          {data.distribution && data.distribution.bins.length ? (
            <Card>
              <CardHeader>
                <CardTitle as="h2">{t("distribution")}</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {/* The table below includes both ends of each range. Expose it once. */}
                <div className="chart-visual" aria-hidden>
                  <ColumnChart
                    caption={t("distribution")}
                    data={data.distribution.bins.map((bin) => ({
                      label: millions(bin.from, locale),
                      value: bin.share_percent,
                      display: `${digits(bin.share_percent, locale)}${locale === "fa" ? "٪" : "%"}`,
                    }))}
                  />
                </div>
                <table className="w-full text-sm">
                  <caption className="sr-only">{t("distribution")}</caption>
                  <tbody>
                    {data.distribution.bins.map((bin) => (
                      <tr key={bin.from} className="border-t border-border/60">
                        <th scope="row" className="py-1 text-start font-normal">
                          {range(bin.from, bin.to, "IRR", locale)}
                        </th>
                        <td className="py-1 tabular-nums">
                          {digits(bin.share_percent, locale)}
                          {locale === "fa" ? "٪" : "%"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          ) : null}
        </>
      ) : null}

      {data.coverage && data.coverage.items.length ? (
        <Card>
          <CardHeader>
            <CardTitle as="h2">{t("cities")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {[
              ...new Map(
                data.coverage.items.filter((item) => item.level === "city").map((item) => [item.location, item]),
              ).values(),
            ].map((item) => (
              <Button key={item.location} asChild size="sm" variant="secondary">
                <AppLink href={filtered({}, salaryPath(role.slug, item.location))}>
                  {cityNames?.[item.location] ?? item.name_fa}
                </AppLink>
              </Button>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {data.advertised && (data.advertised as SalaryCell).status === "ok" ? (
        <Card tone="sunken">
          <CardHeader>
            <CardTitle as="h2">{t("advertised")}</CardTitle>
            <CardDescription>{t("advertisedNote")}</CardDescription>
          </CardHeader>
          <CardContent>
            <p className="text-xl font-semibold tabular-nums">
              {(data.advertised as SalaryCell).p50_range
                ? range(
                    (data.advertised as SalaryCell).p50_range!.min,
                    (data.advertised as SalaryCell).p50_range!.max,
                    "IRR",
                    locale,
                  )
                : "—"}
            </p>
          </CardContent>
        </Card>
      ) : null}
      {ok ? (
        <EmbedCode role={role.slug} location={location} title={`${title} · ${locationName}`} locale={locale} />
      ) : null}
      <p className="text-xs text-muted">
        <AppLink href="/methodology" className="underline">
          {t("basis")}
        </AppLink>
        {cell.data_version ? ` · ${cell.data_version}` : ""}
      </p>
    </div>
  );
}
