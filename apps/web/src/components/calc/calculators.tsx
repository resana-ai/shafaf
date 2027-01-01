"use client";

import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { Calculator, CalendarCheck2, Printer, Share2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { Chips, ProblemAlert } from "@/components/forms/ui";
import { salaryAmount } from "@/lib/amount";
import { type ApiProblem, bff } from "@/lib/client";
import { JalaliMonth } from "@/components/forms/pay-parts";
import { toLatinDigits } from "@resana/ui/format";
import { day, digits, monthLabel, payInput, toman, typedNumber } from "@/lib/format";

type Locale = "fa" | "en";

/** Inputs live in the URL (a shareable link) and nowhere else: nothing typed here is stored by Shafaf. */
function useUrlState(keys: string[]): [Record<string, string>, (next: Record<string, string>) => void] {
  const [state, setState] = useState<Record<string, string>>({});
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    void Promise.resolve().then(() => setState(Object.fromEntries(keys.map((k) => [k, params.get(k) ?? ""]))));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return [
    state,
    (next) => {
      // Only the initial query triggers restoration. The form already invokes
      // the calculation for a submitted draft.
      const params = new URLSearchParams();
      for (const [k, v] of Object.entries(next)) if (v) params.set(k, v);
      window.history.replaceState(null, "", `${window.location.pathname}${params.size ? `?${params}` : ""}`);
    },
  ];
}

function Footer() {
  const t = useTranslations("calc");
  const [copyState, setCopyState] = useState<"copied" | "copyFailed" | null>(null);
  async function share() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopyState("copied");
    } catch {
      setCopyState("copyFailed");
    }
  }
  return (
    <div className="flex flex-wrap items-center gap-3 print:hidden">
      <Button type="button" variant="secondary" size="sm" onClick={() => void share()}>
        <Share2 aria-hidden /> {t("share")}
      </Button>
      <Button type="button" variant="ghost" size="sm" onClick={() => window.print()}>
        <Printer aria-hidden className="size-4" />
        {t("print")}
      </Button>
      <span className="text-xs text-muted">{t("storedNothing")}</span>
      <p className="text-sm" role="status">
        {copyState ? t(copyState) : null}
      </p>
    </div>
  );
}

interface NetGross {
  gross: number;
  net: number;
  tax: number;
  employee_insurance: number;
  employer_insurance: number;
  employer_cost: number;
  breakdown: { label?: string; label_fa?: string; amount?: number; rate?: number }[];
  ruleset: { year: number; version: string; source_ref: string; effective_from: string; reviewed: boolean };
  notes: string[];
}

function payrollYear(year: string) {
  const y = toLatinDigits(year.trim());
  return /^\d{4}$/.test(y) && Number(y) >= 1390 && Number(y) <= 1500 ? Number(y) : null;
}

function payrollInputs(text: string, year: string, children: string) {
  const amount = salaryAmount(text, "toman");
  const count = toLatinDigits(children.trim()) || "0";
  return {
    amount: amount !== null && amount <= 10 ** 12 ? amount : null,
    year: payrollYear(year),
    children: /^\d+$/.test(count) && Number(count) <= 10 ? Number(count) : null,
  };
}

export function NetGrossCalculator({ locale, currentYear }: { locale: Locale; currentYear: number }) {
  const t = useTranslations("calc");
  const tc = useTranslations("common");
  const [url, setUrl] = useUrlState(["amount", "direction", "year", "children"]);
  const [amountText, setAmountText] = useState("");
  const [direction, setDirection] = useState<"gross_to_net" | "net_to_gross">("gross_to_net");
  const [year, setYear] = useState(String(currentYear));
  const [children, setChildren] = useState("0");
  const [result, setResult] = useState<NetGross | null>(null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const started = useRef(false);
  const input = payrollInputs(amountText, year, children);
  const invalid = input.amount === null || input.year === null || input.children === null;
  const years = [currentYear, currentYear - 1, currentYear - 2, currentYear - 3];
  const linkedYear = payrollYear(url.year ?? "");
  if (linkedYear !== null && !years.includes(linkedYear)) years.push(linkedYear);

  useEffect(() => {
    if (started.current || !url.amount) return;
    started.current = true;
    void Promise.resolve().then(() => {
      setAmountText(url.amount ?? "");
      if (url.direction === "net_to_gross") setDirection("net_to_gross");
      if (url.year) setYear(toLatinDigits(url.year.trim()));
      if (url.children) setChildren(url.children);
      const restored = payrollInputs(url.amount ?? "", url.year || String(currentYear), url.children ?? "");
      void run(restored, url.direction === "net_to_gross" ? "net_to_gross" : "gross_to_net");
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url]);

  async function run(values: ReturnType<typeof payrollInputs>, dir: string) {
    const { amount, year, children } = values;
    if (amount === null || year === null || children === null) return;
    setBusy(true);
    setProblem(null);
    const r = await bff<NetGross>("calculator/net-gross", {
      body: { amount, direction: dir, year, allowances: { children } },
    });
    setBusy(false);
    if (r.ok) setResult(r.data);
    else {
      setResult(null);
      setProblem(r.problem);
    }
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[22rem_1fr]">
      <form
        className="print:hidden"
        noValidate
        onChange={() => {
          setResult(null);
          setProblem(null);
        }}
        onSubmit={(event) => {
          event.preventDefault();
          if (busy || invalid) return;
          setUrl({ amount: amountText, direction, year, children });
          void run(input, direction);
        }}
      >
        <fieldset disabled={busy} className="min-w-0 space-y-4">
          <Field label={t("direction")}>
            <Chips
              name="direction"
              label={t("direction")}
              value={direction}
              onChange={setDirection}
              options={[
                { value: "gross_to_net", label: t("grossToNet") },
                { value: "net_to_gross", label: t("netToGross") },
              ]}
            />
          </Field>
          <Field
            label={t("amount")}
            required
            hint={t("amountHint")}
            error={amountText && input.amount === null ? t("badAmount") : undefined}
          >
            <Input
              inputMode="decimal"
              dir="ltr"
              value={payInput(amountText, locale)}
              onChange={(e) => setAmountText(e.target.value)}
            />
          </Field>
          <Field label={t("year")} error={input.year === null ? t("badYear") : undefined}>
            <NativeSelect value={input.year ?? ""} onChange={(e) => setYear(e.target.value)}>
              {input.year === null ? (
                <option value="" disabled>
                  —
                </option>
              ) : null}
              {years.map((value) => (
                <option key={value} value={value}>
                  {digits(value, locale)}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label={t("children")} optional error={input.children === null ? t("badChildren") : undefined}>
            <Input
              inputMode="numeric"
              dir="ltr"
              value={payInput(children, locale)}
              onChange={(e) => setChildren(e.target.value)}
            />
          </Field>
          <Button type="submit" loading={busy} disabled={invalid}>
            <Calculator aria-hidden /> {t("compute")}
          </Button>
        </fieldset>
      </form>
      <div className="space-y-4" aria-live="polite">
        <ProblemAlert problem={problem} />
        {result ? (
          <>
            <dl className="grid gap-3 sm:grid-cols-3">
              {(
                [
                  ["gross", result.gross],
                  ["net", result.net],
                  ["employerCost", result.employer_cost],
                ] as const
              ).map(([key, value]) => (
                <div key={key} className="rounded-lg border border-border bg-surface p-4">
                  <dt className="text-sm text-muted">{t(key)}</dt>
                  <dd className="text-xl font-bold tabular-nums" data-testid={`calc-${key}`}>
                    {toman(value, locale)} <span className="text-sm font-normal">{tc("toman")}</span>
                  </dd>
                </div>
              ))}
            </dl>
            <table className="w-full text-sm">
              <caption className="mb-1 text-start font-semibold">{t("breakdown")}</caption>
              <tbody>
                <tr className="border-t border-border/60">
                  <th scope="row" className="py-1 text-start font-normal">
                    {t("insurance")}
                  </th>
                  <td className="tabular-nums">{toman(result.employee_insurance, locale)}</td>
                </tr>
                <tr className="border-t border-border/60">
                  <th scope="row" className="py-1 text-start font-normal">
                    {t("tax")}
                  </th>
                  <td className="tabular-nums">{toman(result.tax, locale)}</td>
                </tr>
                <tr className="border-t border-border/60">
                  <th scope="row" className="py-1 text-start font-normal">
                    {t("employerInsurance")}
                  </th>
                  <td className="tabular-nums">{toman(result.employer_insurance, locale)}</td>
                </tr>
              </tbody>
            </table>
            <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
              <CalendarCheck2 aria-hidden className="size-4" />{" "}
              {t("rulesOf", {
                year: digits(result.ruleset.year, locale),
                from: day(result.ruleset.effective_from, locale),
              })}
              <Badge tone={result.ruleset.reviewed ? "success" : "warning"}>
                {result.ruleset.reviewed ? t("reviewed") : t("unreviewed")}
              </Badge>
            </p>
            {result.notes.map((n) => (
              <Alert key={n} tone="info">
                {n}
              </Alert>
            ))}
            <Footer />
          </>
        ) : (
          <p className="text-sm text-muted">{t("netGrossLead")}</p>
        )}
      </div>
    </div>
  );
}

function projectionInput(text: string, inflation: string, months: string) {
  const amount = salaryAmount(text, "toman");
  const rate = toLatinDigits(inflation.trim()).replace("٫", ".");
  const count = toLatinDigits(months.trim());
  const percent = /^(?:\d+(?:\.\d*)?|\.\d+)$/.test(rate) ? Number(rate) : NaN;
  const duration = /^\d+$/.test(count) ? Number(count) : NaN;
  return {
    amount: amount !== null && amount <= 10 ** 13 ? amount : null,
    percent: percent >= 0 && percent <= 500 ? percent : null,
    months: duration >= 1 && duration <= 120 ? duration : null,
  };
}

export function RealValueCalculator({ locale, currentMonth }: { locale: Locale; currentMonth: string }) {
  const t = useTranslations("calc");
  const tc = useTranslations("common");
  const [url, setUrl] = useUrlState(["amount", "from", "to", "inflation", "months"]);
  const [amountText, setAmountText] = useState("");
  const [from, setFrom] = useState("1404-01");
  const [to, setTo] = useState(currentMonth);
  const [inflation, setInflation] = useState("30");
  const [months, setMonths] = useState("12");
  const [result, setResult] = useState<{
    amount: number;
    fallback?: boolean;
    to_month_used?: string;
    note?: string;
  } | null>(null);
  const [future, setFuture] = useState<{ real_value: number } | null>(null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const started = useRef(false);

  const input = projectionInput(amountText, inflation, months);
  const invalid = input.amount === null || input.percent === null || input.months === null;

  async function run(values: ReturnType<typeof projectionInput>, f: string, tt: string) {
    const { amount, percent, months } = values;
    if (amount === null || percent === null || months === null) return;
    setBusy(true);
    setProblem(null);
    const real = await bff<typeof result>("calculator/real-value", {
      body: { amount, from_month: f, to_month: tt || null },
    });
    const fut = await bff<typeof future>("calculator/future-value", {
      body: { amount, annual_inflation_percent: percent, months },
    });
    setBusy(false);
    setProblem(!real.ok ? real.problem : !fut.ok ? fut.problem : null);
    setResult(real.ok ? real.data : null);
    setFuture(fut.ok ? fut.data : null);
  }
  useEffect(() => {
    if (started.current || !url.amount) return;
    started.current = true;
    void Promise.resolve().then(() => {
      setAmountText(url.amount ?? "");
      const start = toLatinDigits(url.from || from);
      const end = toLatinDigits(url.to || to);
      setFrom(start);
      setTo(end);
      if (url.inflation) setInflation(url.inflation);
      if (url.months) setMonths(url.months);
      void run(projectionInput(url.amount ?? "", url.inflation || inflation, url.months || months), start, end);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url]);

  return (
    <div className="grid gap-8 lg:grid-cols-[22rem_1fr]">
      <form
        className="print:hidden"
        noValidate
        onChange={() => {
          setResult(null);
          setFuture(null);
          setProblem(null);
        }}
        onSubmit={(e) => {
          e.preventDefault();
          if (busy || invalid) return;
          setUrl({ amount: amountText, from, to, inflation, months });
          void run(input, from, to);
        }}
      >
        <fieldset disabled={busy} className="min-w-0 space-y-4">
          <Field
            label={t("amountOnly")}
            required
            error={amountText && input.amount === null ? t("badAmount") : undefined}
          >
            <Input
              inputMode="decimal"
              dir="ltr"
              value={payInput(amountText, locale)}
              onChange={(e) => setAmountText(e.target.value)}
            />
          </Field>
          <JalaliMonth label={t("fromMonth")} value={from} onChange={setFrom} locale={locale} years={11} />
          <JalaliMonth label={t("toMonth")} value={to} onChange={setTo} locale={locale} years={11} />
          <Field
            label={t("inflation")}
            hint={t("inflationNote")}
            error={input.percent === null ? t("badInflation") : undefined}
          >
            <Input
              inputMode="decimal"
              dir="ltr"
              value={payInput(inflation, locale)}
              onChange={(e) => setInflation(e.target.value)}
            />
          </Field>
          <Field
            label={`${t("futureValue")} (${t("months")})`}
            error={input.months === null ? t("badMonths") : undefined}
          >
            <Input
              inputMode="numeric"
              dir="ltr"
              value={payInput(months, locale)}
              onChange={(e) => setMonths(e.target.value)}
            />
          </Field>
          <Button type="submit" loading={busy} disabled={invalid}>
            <Calculator aria-hidden /> {t("compute")}
          </Button>
        </fieldset>
      </form>
      <div className="space-y-4" aria-live="polite">
        <ProblemAlert problem={problem} />
        {result || future ? (
          <dl className="grid gap-3 sm:grid-cols-2">
            {result ? (
              <div className="rounded-lg border border-border bg-surface p-4">
                <dt className="text-sm text-muted">{t("result")}</dt>
                <dd className="text-xl font-bold tabular-nums" data-testid="real-value">
                  {toman(result.amount, locale)} <span className="text-sm font-normal">{tc("toman")}</span>
                </dd>
              </div>
            ) : null}
            {future ? (
              <div className="rounded-lg border border-border bg-surface p-4">
                <dt className="text-sm text-muted">{t("futureValue")}</dt>
                <dd className="text-xl font-bold tabular-nums">
                  {toman(future.real_value, locale)} <span className="text-sm font-normal">{tc("toman")}</span>
                </dd>
              </div>
            ) : null}
          </dl>
        ) : (
          <p className="text-sm text-muted">{t("realLead")}</p>
        )}
        {result?.fallback && result.to_month_used ? (
          <Alert tone="info">
            {t("indexMonth", { requested: monthLabel(to, locale), used: monthLabel(result.to_month_used, locale) })}
          </Alert>
        ) : null}
        {result?.note ? <Alert tone="info">{result.note}</Alert> : null}
        {result || future ? <Footer /> : null}
      </div>
    </div>
  );
}

function fxAmount(text: string, direction: string) {
  // FxIn takes whole foreign units or whole rials. Only the toman input needs scaling.
  const amount = salaryAmount(text, direction === "from_irr" ? "toman" : "rial");
  return amount !== null && amount <= 10 ** 13 ? amount : null;
}

export function FxCalculator({ locale }: { locale: Locale }) {
  const t = useTranslations("calc");
  const [url, setUrl] = useUrlState(["amount", "pair", "direction", "kind"]);
  const [amountText, setAmountText] = useState("");
  const [pair, setPair] = useState("USD/IRR");
  const [direction, setDirection] = useState<"to_irr" | "from_irr">("to_irr");
  const [kind, setKind] = useState<"official" | "market">("market");
  const [result, setResult] = useState<{
    amount: number;
    rate: number;
    pair: string;
    kind: string;
    rate_date: string;
    source: string;
    note: string;
  } | null>(null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const started = useRef(false);

  async function run(amount: number | null, p: string, d: string, k: string) {
    if (amount === null) return;
    setBusy(true);
    setProblem(null);
    const r = await bff<NonNullable<typeof result>>("calculator/fx", {
      body: { amount, pair: p, direction: d, kind: k },
    });
    setBusy(false);
    if (r.ok) setResult(r.data);
    else {
      setResult(null);
      setProblem(r.problem);
    }
  }
  useEffect(() => {
    if (started.current || !url.amount) return;
    started.current = true;
    void Promise.resolve().then(() => {
      setAmountText(url.amount ?? "");
      if (url.pair) setPair(url.pair);
      if (url.direction === "from_irr") setDirection("from_irr");
      if (url.kind === "official") setKind("official");
      const restoredDirection = url.direction || direction;
      void run(fxAmount(url.amount ?? "", restoredDirection), url.pair || pair, restoredDirection, url.kind || kind);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url]);

  const toIrr = direction === "to_irr";
  const amount = fxAmount(amountText, direction);
  return (
    <div className="grid gap-8 lg:grid-cols-[22rem_1fr]">
      <form
        className="print:hidden"
        noValidate
        onChange={() => {
          setResult(null);
          setProblem(null);
        }}
        onSubmit={(e) => {
          e.preventDefault();
          if (busy || amount === null) return;
          setUrl({ amount: amountText, pair, direction, kind });
          void run(amount, pair, direction, kind);
        }}
      >
        <fieldset disabled={busy} className="min-w-0 space-y-4">
          <Field label={t("pair")}>
            <NativeSelect value={pair} onChange={(e) => setPair(e.target.value)}>
              <option value="USD/IRR">{t("usd")}</option>
              <option value="EUR/IRR">{t("eur")}</option>
            </NativeSelect>
          </Field>
          <Field label={t("direction")}>
            <Chips
              name="fxdir"
              label={t("direction")}
              value={direction}
              onChange={setDirection}
              options={[
                { value: "to_irr", label: t("toToman") },
                { value: "from_irr", label: t("fromToman") },
              ]}
            />
          </Field>
          <Field label={t("rateKind")}>
            <Chips
              name="fxkind"
              label={t("rateKind")}
              value={kind}
              onChange={setKind}
              options={[
                { value: "market", label: t("market") },
                { value: "official", label: t("official") },
              ]}
            />
          </Field>
          <Field
            label={toIrr ? t("amountForeign") : t("amountOnly")}
            required
            error={amountText && amount === null ? (toIrr ? t("badForeign") : t("badAmount")) : undefined}
          >
            <Input
              inputMode="decimal"
              dir="ltr"
              value={payInput(amountText, locale)}
              onChange={(e) => setAmountText(e.target.value)}
            />
          </Field>
          <Button type="submit" loading={busy} disabled={amount === null}>
            <Calculator aria-hidden /> {t("compute")}
          </Button>
        </fieldset>
      </form>
      <div className="space-y-4" aria-live="polite">
        <ProblemAlert problem={problem} />
        {result ? (
          <>
            <p
              className="rounded-lg border border-border bg-surface p-4 text-xl font-bold tabular-nums"
              data-testid="fx-result"
            >
              {toIrr
                ? `${toman(result.amount, locale)} ${t("tomanUnit")}`
                : `${digits(result.amount.toLocaleString("en"), locale)} ${result.pair.split("/")[0]}`}
            </p>
            <p className="text-sm text-muted">
              {t("rate")}: {typedNumber(String(result.rate), locale)} · {t("asOf")}: {day(result.rate_date, locale)} ·{" "}
              {t("source")}: {result.source}
            </p>
            <Alert tone="info">{result.note}</Alert>
            <Footer />
          </>
        ) : (
          <p className="text-sm text-muted">{t("fxLead")}</p>
        )}
      </div>
    </div>
  );
}
