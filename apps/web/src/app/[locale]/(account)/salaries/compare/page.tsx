import { Scale } from "lucide-react";
import { ProductFigure } from "@/components/product-figure";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { call } from "@/lib/api";
import { loadDirectory, loadLocations } from "@/lib/data";
import { digits, EXPERIENCE_BANDS, money, bandText, day, monthLabel, seasonLabel } from "@/lib/format";
import type { Location, Role, SalaryCell } from "@/lib/types";

type S = Promise<Record<string, string | string[] | undefined>>;
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";

interface Cell extends SalaryCell {
  percentiles?: Record<string, { amount: number }>;
  latest_season?: { year: number; season: number } | null;
}

/** Up to three cells side by side, under the same thresholds as the single page. A plain GET form: the comparison is a shareable link. */
export default async function ComparePage({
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
  const t = await getTranslations("salaries");
  const tc = await getTranslations("common");
  const [roles, locations]: [Role[], Location[]] = await Promise.all([loadDirectory(), loadLocations()]);
  const wanted = [1, 2, 3]
    .map((n) => ({
      n,
      role: first(sp[`r${n}`]),
      location: first(sp[`l${n}`]) || "country:ir",
      experience: first(sp[`e${n}`]) || "all",
    }))
    .filter((c) => c.role);
  const basis = first(sp.basis) === "nominal" ? "nominal" : "real";
  const pay = first(sp.pay) === "gross" ? "gross" : "net";
  const result =
    wanted.length >= 2
      ? await call<{ items: Cell[] }>("/v1/salaries/compare", {
          auth: true,
          method: "POST",
          body: {
            cells: wanted.map((c) => ({ role: c.role, location: c.location, experience: c.experience })),
            basis,
            pay,
          },
        })
      : null;
  const noAccess = result?.status === 403;
  const failedIndex = result?.problem?.cell_index;
  const failedChoice = typeof failedIndex === "number" ? wanted[failedIndex]?.n : undefined;
  return (
    <div className="space-y-6">
      <div className="workspace-intro section-intro">
        <PageHeader title={t("compareTitle")} description={t("compareHint")} />
        <ProductFigure panel links={["/salaries", "/calculator"]} />
      </div>
      <form method="get" className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-sm">
            <span className="block">{t("basis")}</span>
            <NativeSelect name="basis" defaultValue={basis}>
              <option value="real">{t("real")}</option>
              <option value="nominal">{t("nominal")}</option>
            </NativeSelect>
          </label>
          <label className="space-y-1 text-sm">
            <span className="block">{t("payType")}</span>
            <NativeSelect name="pay" defaultValue={pay}>
              <option value="net">{t("net")}</option>
              <option value="gross">{t("gross")}</option>
            </NativeSelect>
          </label>
        </div>
        {[1, 2, 3].map((n) => (
          <fieldset key={n} className="grid gap-3 rounded-lg border border-border bg-surface p-3 sm:grid-cols-3">
            <legend className="px-1 text-sm font-semibold">{t("cellN", { n: digits(n, lang) })}</legend>
            <label className="space-y-1 text-sm">
              <span className="block text-muted">{t("role")}</span>
              <NativeSelect name={`r${n}`} defaultValue={first(sp[`r${n}`])}>
                <option value="">—</option>
                {roles.map((r) => (
                  <option key={r.id} value={r.slug}>
                    {lang === "fa" ? r.title_fa : r.title_en}
                  </option>
                ))}
              </NativeSelect>
            </label>
            <label className="space-y-1 text-sm">
              <span className="block text-muted">{t("place")}</span>
              <NativeSelect name={`l${n}`} defaultValue={first(sp[`l${n}`]) || "country:ir"}>
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>
                    {lang === "fa" ? l.name_fa : l.name_en}
                  </option>
                ))}
              </NativeSelect>
            </label>
            <label className="space-y-1 text-sm">
              <span className="block text-muted">{t("experience")}</span>
              <NativeSelect name={`e${n}`} defaultValue={first(sp[`e${n}`]) || "all"}>
                <option value="all">—</option>
                {EXPERIENCE_BANDS.map((b) => (
                  <option key={b} value={b}>
                    {bandText(b, lang)}
                  </option>
                ))}
              </NativeSelect>
            </label>
          </fieldset>
        ))}
        <Button type="submit">
          <Scale aria-hidden /> {t("compareAction")}
        </Button>
      </form>
      {noAccess ? (
        <Alert tone="ai" title={t("unlock")}>
          {t("unlockBody")}{" "}
          <AppLink href="/contribute/salary" className="underline">
            {t("sharePay")}
          </AppLink>
        </Alert>
      ) : null}
      {result && !result.ok && !noAccess ? (
        <Alert tone="warning">
          {failedChoice ? <strong>{t("cellN", { n: digits(failedChoice, lang) })} · </strong> : null}
          {result.status === 422 && result.problem?.code === "cell_below_threshold"
            ? t("compareBelow")
            : result.status === 409
              ? t("basisMismatch")
              : t("compareError")}
        </Alert>
      ) : null}
      {result?.data ? (
        <Table aria-label={t("compareTitle")}>
          <THead>
            <TR>
              <TH scope="col">{t("role")}</TH>
              <TH scope="col">{t("place")}</TH>
              <TH scope="col">{t("p25")}</TH>
              <TH scope="col">{t("p50")}</TH>
              <TH scope="col">{t("p75")}</TH>
              <TH scope="col">{t("n")}</TH>
              <TH scope="col">{t("sampleAge")}</TH>
            </TR>
          </THead>
          <TBody>
            {result.data.items.map((c, i) => (
              <TR key={`${c.cell_key}-${i}`}>
                <TD mobileLabel={t("role")}>
                  {lang === "fa" ? c.role.title_fa : c.role.title_en}
                  <div className="text-xs text-muted">
                    {c.experience_band === "all"
                      ? t("allExperience")
                      : `${bandText(c.experience_band, lang)} ${t("years")}`}
                  </div>
                  <div className="text-xs text-muted">
                    {t(c.pay)} · {tc("perMonth")} · {t(c.basis)}
                  </div>
                  {c.basis === "real" && c.cpi_base_month ? (
                    <div className="text-xs text-muted">
                      {t("cpiBase")} {monthLabel(c.cpi_base_month, lang)}
                    </div>
                  ) : null}
                </TD>
                <TD mobileLabel={t("place")}>
                  {lang === "fa" ? c.location.name_fa : c.location.name_en}
                  {c.fallback_from ? ` (${t("fallback", { level: t(`level.${c.level as "city"}` as never) })})` : ""}
                </TD>
                <TD mobileLabel={t("p25")} className="tabular-nums">
                  {money(c.percentiles?.p25?.amount, c.currency, lang)}
                </TD>
                <TD mobileLabel={t("p50")} className="tabular-nums font-semibold">
                  {money(c.percentiles?.p50?.amount, c.currency, lang)}
                </TD>
                <TD mobileLabel={t("p75")} className="tabular-nums">
                  {money(c.percentiles?.p75?.amount, c.currency, lang)}
                </TD>
                <TD mobileLabel={t("n")} className="tabular-nums">
                  {c.n_bucket ? bandText(c.n_bucket, lang) : "—"}
                  {c.n_bucket === "5-9" || c.confidence === "low" ? (
                    <div className="mt-1 max-w-52 whitespace-normal text-xs font-medium">{t("smallSample")}</div>
                  ) : null}
                </TD>
                <TD mobileLabel={t("sampleAge")}>
                  {c.latest_season ? (
                    <>
                      {t("latestSeason")} · {seasonLabel(c.latest_season.year, c.latest_season.season, lang)}
                    </>
                  ) : (
                    t("unknownSeason")
                  )}
                  {c.published_at ? (
                    <div className="text-xs text-muted">
                      {t("publication")} <time dateTime={c.published_at}>{day(c.published_at, lang)}</time>
                    </div>
                  ) : null}
                </TD>
              </TR>
            ))}
          </TBody>
        </Table>
      ) : null}
    </div>
  );
}
