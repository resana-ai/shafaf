import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { call, optional } from "@/lib/api";
import { loadDirectory, TAGS } from "@/lib/data";
import { bandText, day, digits, range, typedNumber } from "@/lib/format";
import type { SalaryCell } from "@/lib/types";

type Search = Record<string, string | string[] | undefined>;
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

interface Remote extends Partial<SalaryCell> {
  status: string;
  percentiles?: Record<string, { amount: number; currency: string }>;
  toman_equivalent?: { rate: number; rate_date: string; source: string; kind: string; p50_toman: number } | null;
}

/** Pay in foreign currency for work with a foreign employer: a series of its own, never mixed with rial pay. */
export async function RemotePageBody({ locale, auth, search }: { locale: "fa" | "en"; auth: boolean; search: Search }) {
  setRequestLocale(locale);
  const t = await getTranslations("salaries");
  const tc = await getTranslations("common");
  const roles = await loadDirectory();
  const slug = first(search.role) ?? roles.find((r) => r.has_data)?.slug ?? roles[0]?.slug;
  const currency = first(search.currency) === "EUR" ? "EUR" : "USD";
  const r = slug
    ? await call<Remote>(
        `/v1/salaries/remote?role=${encodeURIComponent(slug)}&currency=${currency}`,
        auth ? { auth: true } : { tags: [TAGS.salaries] },
      )
    : null;
  const data = r ? optional(r) : null;
  const money = (cents: number) =>
    `${digits(Math.round(cents / 100).toLocaleString(locale === "fa" ? "fa-IR" : "en"), locale)} ${currency}`;
  return (
    <div className="space-y-6">
      <PageHeader title={t("remoteTitle")} description={t("remoteBody")} />
      <form method="get" className="flex flex-wrap items-end gap-3" role="search" aria-label={t("remoteTitle")}>
        <label className="space-y-1 text-sm">
          <span className="block text-muted">{t("role")}</span>
          <NativeSelect name="role" defaultValue={slug}>
            {roles.map((x) => (
              <option key={x.id} value={x.slug}>
                {locale === "fa" ? x.title_fa : x.title_en}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="space-y-1 text-sm">
          <span className="block text-muted">{t("currency")}</span>
          <NativeSelect name="currency" defaultValue={currency}>
            <option value="USD">USD</option>
            <option value="EUR">EUR</option>
          </NativeSelect>
        </label>
        <Button type="submit">{tc("search")}</Button>
      </form>
      {data?.status === "ok" ? (
        <section className="space-y-3 rounded-lg border border-border bg-surface p-4" aria-live="polite">
          <p className="text-3xl font-bold tabular-nums" data-testid="remote-figure">
            {data.percentiles?.p50
              ? money(data.percentiles.p50.amount)
              : data.p50_range
                ? `${money(data.p50_range.min)} – ${money(data.p50_range.max)}`
                : "—"}
            <span className="ms-2 text-base font-normal text-muted">{tc("perMonth")}</span>
          </p>
          <p className="text-sm text-muted">
            {t("n")}: {data.n_bucket ? bandText(data.n_bucket, locale) : "—"}
          </p>
          {data.toman_equivalent ? (
            <p className="text-sm">
              {t("tomanEquivalent")}:{" "}
              <strong className="tabular-nums">
                {digits(data.toman_equivalent.p50_toman.toLocaleString(locale === "fa" ? "fa-IR" : "en"), locale)}
              </strong>{" "}
              {tc("toman")} · {t("rate")}: {typedNumber(String(data.toman_equivalent.rate), locale)} · {t("asOf")}:{" "}
              {day(data.toman_equivalent.rate_date, locale)} · {t("source")}: {data.toman_equivalent.source}
            </p>
          ) : null}
          {!data.percentiles ? (
            <Alert tone="ai" title={t("unlock")}>
              {t("unlockBody")}{" "}
              <AppLink href="/contribute/salary" className="underline">
                {t("sharePay")}
              </AppLink>
            </Alert>
          ) : null}
        </section>
      ) : (
        <Alert tone="info">{t("remoteNone")}</Alert>
      )}
      <p className="text-xs text-muted">{t("remoteSeparate")}</p>
    </div>
  );
}

export { range };
