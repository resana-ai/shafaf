"use client";

import { ArrowLeft, Calculator, ChevronDown, SlidersHorizontal } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { Steps } from "@resana/ui/steps";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { BenefitPicker, type Benefits, PayMonth } from "@/components/forms/pay-parts";
import { EntityPicker, type Pick } from "@/components/forms/role-picker";
import { Chips, ProblemAlert } from "@/components/forms/ui";
import { VerifySection } from "@/components/forms/verify-section";
import { Link } from "@/i18n/navigation";
import { type ApiProblem, bff, fieldErrors, newKey } from "@/lib/client";
import { bandText, EXPERIENCE_BANDS, monthLabel, payInput, salaryPath } from "@/lib/format";
import { salaryAmount } from "@/lib/amount";

interface Props {
  locale: "fa" | "en";
  locations: { id: string; name_fa: string; name_en: string }[];
  initialRole?: Pick | null;
  initialLocation?: string;
}

interface Warning {
  code: string;
  question?: "unit" | "period" | "net_gross" | string;
  candidates?: { amount: number; currency: string; label: string }[];
  detail_fa?: string;
  message_fa?: string;
}

type PayPeriod = "monthly" | "annual" | "hourly";
interface PayDraft {
  period: PayPeriod;
  kind: "net" | "gross";
  amountText: string;
  bonusText: string;
}
const emptyPay: PayDraft = { period: "monthly", kind: "net", amountText: "", bonusText: "" };

interface Correction {
  amount: number;
  period: PayPeriod;
  toman: number;
}

/** Three short steps; the amount is checked for a unit or period slip before anything is stored. */
export function SalaryWizard({ locale, locations, initialRole = null, initialLocation = "city:tehran" }: Props) {
  const t = useTranslations("form");
  const tc = useTranslations("common");
  const tm = useTranslations("contribute");
  const tme = useTranslations("me");
  const [step, setStep] = useState(0);
  const [role, setRole] = useState<Pick | null>(initialRole);
  const [location, setLocation] = useState(initialLocation);
  const [experience, setExperience] = useState<string>("3-5");
  const [company, setCompany] = useState<Pick | null>(null);
  const [employment, setEmployment] = useState("full_time");
  const [unit, setUnit] = useState<"toman" | "rial">("toman");
  const [drafts, setDrafts] = useState({ IRR: emptyPay, USD: emptyPay });
  const [benefits, setBenefits] = useState<Benefits>({});
  const [delay, setDelay] = useState("");
  const [payMonth, setPayMonth] = useState("");
  const [warnings, setWarnings] = useState<Warning[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ id: string; access: { unlock_until: string } } | null>(null);
  const key = useRef(newKey());

  function edit() {
    setConfirmed(false);
    setWarnings([]);
    setProblem(null);
    setStep(step - 1);
  }

  const remoteAbroad = location === "remote_international";
  // A location change selects a currency. It cannot convert the amount or its pay period.
  const currency = remoteAbroad ? "USD" : "IRR";
  const { amountText, bonusText, period, kind } = drafts[currency];
  function updatePay(patch: Partial<PayDraft>) {
    setDrafts((current) => ({ ...current, [currency]: { ...current[currency], ...patch } }));
  }
  const effectiveUnit = remoteAbroad ? "usd" : unit;
  const base = salaryAmount(amountText, effectiveUnit);
  const bonus = salaryAmount(bonusText, effectiveUnit);
  const factor = effectiveUnit === "usd" ? 100 : effectiveUnit === "toman" ? 10 : 1;
  const parsed = base === null ? null : base / factor;
  const unitLabel = effectiveUnit === "toman" ? tc("toman") : effectiveUnit === "usd" ? "USD" : t("rial");
  const number = new Intl.NumberFormat(locale === "fa" ? "fa-IR" : "en");

  function correction(label: string): Correction | null {
    if (base === null || effectiveUnit === "usd") return null;
    // The API compares monthly rials, rounded for annual input. Apply a unit change once to
    // the original figure, in its original pay period. A period change keeps the typed figure.
    if (label === "if_annual") return { period: "annual", amount: base, toman: Math.round(base / 12) / 10 };
    if (label === "if_monthly") return { period: "monthly", amount: base, toman: base / 10 };
    const amount = label === "if_toman_was_rial" ? base / 10 : label === "if_rial_was_toman" ? base * 10 : 0;
    if (!Number.isSafeInteger(amount) || amount <= 0) return null;
    return { period, amount, toman: amount / 10 };
  }

  function applyCandidate(next: Correction) {
    updatePay({ period: next.period, amountText: next.amount === base ? amountText : String(next.amount / factor) });
    setWarnings([]);
    setConfirmed(false);
    setStep(1);
  }

  function body() {
    const payload: Record<string, unknown> = {
      role_id: role?.id,
      location,
      experience_band: experience,
      company_id: company?.id ?? null,
      employment_type: employment,
      pay_period: period,
      entered_unit: effectiveUnit,
      unit_confirmed: confirmed,
      pay_delay: delay || null,
      period: payMonth || null,
      benefits: Object.fromEntries(Object.entries(benefits).filter(([, on]) => on)),
    };
    payload[kind === "net" ? "base_net" : "base_gross"] = { amount: base, currency };
    if (bonus !== null) payload.bonus_annual = { amount: bonus, currency };
    return payload;
  }

  async function next() {
    setProblem(null);
    setErrors({});
    if (step === 0) {
      if (!role) return setErrors({ role_id: t("rolePlaceholder") });
      return setStep(1);
    }
    if (step === 1) {
      if (base === null) return setErrors({ amount: amountText.trim() ? tme("badAmount") : t("atLeastOne") });
      if (bonusText.trim() && bonus === null) return setErrors({ bonus_annual: tme("badAmount") });
      if (period === "hourly" && employment === "full_time") return setErrors({ pay_period: t("hourlyNeeds") });
      setBusy(true);
      const r = await bff<{ ok: boolean; warnings: Warning[] }>("salary-submissions/preflight", { body: body() });
      setBusy(false);
      if (!r.ok) {
        setProblem(r.problem);
        setErrors(fieldErrors(r.problem));
        return;
      }
      const checks = r.data?.warnings ?? [];
      if (checks.some((w) => w.code === "role-not-found")) {
        setRole(null);
        setErrors({ role_id: t("rolePlaceholder") });
        setStep(0);
        return;
      }
      setWarnings(checks);
      setConfirmed(false);
      setStep(2);
    }
  }

  async function submit() {
    setBusy(true);
    setProblem(null);
    const r = await bff<{ id: string; access: { unlock_until: string } }>("salary-submissions", {
      body: body(),
      idempotencyKey: key.current,
    });
    setBusy(false);
    if (!r.ok) {
      if (r.status === 422 && r.problem?.code === "unit-confirmation-required") {
        // The reference may have changed since preflight. Reopen the decision for this amount.
        const question = r.problem.question;
        setWarnings([
          {
            code: r.problem.code,
            question: question === "period" || question === "net_gross" ? question : "unit",
          },
        ]);
        setConfirmed(false);
        return;
      }
      setProblem(r.problem);
      setErrors(fieldErrors(r.problem));
      return;
    }
    setDone(r.data);
  }

  if (done) {
    return (
      <div className="space-y-6" data-testid="salary-accepted">
        <Alert tone="success" title={t("accepted")}>
          {role ? (
            <Link href={salaryPath(role.slug, location) as never} className="underline">
              {locale === "fa" ? "دیدن آمار کامل" : "See the full figures"}
            </Link>
          ) : null}
        </Alert>
        <VerifySection submissionId={done.id} locale={locale} />
      </div>
    );
  }

  const pending = warnings.filter((w) => w.code === "unit-confirmation-required" || w.code === "net-above-gross");
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (busy) return;
        if (step < 2) void next();
        else if (pending.length === 0 || confirmed) void submit();
      }}
      className="space-y-6"
      noValidate
    >
      <Steps
        current={step}
        locale={locale}
        steps={[
          { id: "who", label: t("role") },
          { id: "pay", label: t("net") },
          { id: "review", label: t("review") },
        ]}
      />
      <ProblemAlert
        problem={problem}
        shown={
          step === 0
            ? ["role_id", "location", "company_id"]
            : step === 1
              ? ["amount", "base_net", "base_gross", "pay_period", "employment_type", "bonus_annual"]
              : []
        }
      />

      {step === 0 ? (
        <div className="space-y-5">
          <Field label={t("role")} required error={errors.role_id}>
            <EntityPicker
              kind="roles"
              locale={locale}
              value={role}
              onChange={setRole}
              placeholder={t("rolePlaceholder")}
            />
          </Field>
          <Field label={t("location")} error={errors.location}>
            <NativeSelect value={location} onChange={(event) => setLocation(event.target.value)}>
              {locations.map((l) => (
                <option key={l.id} value={l.id}>
                  {locale === "fa" ? l.name_fa : l.name_en}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label={t("experience")}>
            <Chips
              name="exp"
              label={t("experience")}
              value={experience}
              onChange={setExperience}
              options={EXPERIENCE_BANDS.map((b) => ({ value: b, label: bandText(b, locale) }))}
            />
          </Field>
          <Field label={t("company")} optional error={errors.company_id} hint={t("companyHint")}>
            <EntityPicker kind="companies" locale={locale} value={company} onChange={setCompany} />
          </Field>
        </div>
      ) : null}

      {step === 1 ? (
        <fieldset disabled={busy} className="min-w-0 space-y-5">
          <Field label={t("employment")} error={errors.employment_type}>
            <Chips
              name="emp"
              label={t("employment")}
              value={employment}
              onChange={setEmployment}
              options={[
                { value: "full_time", label: t("fullTime") },
                { value: "part_time", label: t("partTime") },
                { value: "contract", label: t("contract") },
                { value: "hourly", label: t("hourlyPay") },
              ]}
            />
          </Field>
          <Field label={t("payPeriod")} error={errors.pay_period}>
            <Chips<PayPeriod>
              name="per"
              label={t("payPeriod")}
              value={period}
              onChange={(period) => updatePay({ period })}
              options={[
                { value: "monthly", label: t("monthly") },
                { value: "annual", label: t("annual") },
                { value: "hourly", label: t("hourly") },
              ]}
            />
          </Field>
          {remoteAbroad ? (
            <p className="text-sm">
              {t("unit")} <bdi className="font-medium">USD</bdi>
            </p>
          ) : (
            <Field label={t("unit")}>
              <Chips
                name="unit"
                label={t("unit")}
                value={unit}
                onChange={(value) => setUnit(value as "toman" | "rial")}
                options={[
                  { value: "toman", label: t("toman") },
                  { value: "rial", label: t("rial") },
                ]}
              />
            </Field>
          )}
          <Field
            label={kind === "net" ? t("net") : t("gross")}
            required
            error={errors.amount ?? errors.base_net ?? errors.base_gross}
            hint={parsed ? number.format(parsed) : undefined}
          >
            <Input
              inputMode="decimal"
              dir="ltr"
              value={payInput(amountText, locale)}
              onChange={(event) => updatePay({ amountText: event.target.value })}
              aria-label={kind === "net" ? t("net") : t("gross")}
            />
          </Field>
          <div className="flex gap-3">
            <Button
              type="button"
              size="sm"
              variant={kind === "net" ? "primary" : "secondary"}
              onClick={() => updatePay({ kind: "net" })}
            >
              <Calculator aria-hidden /> {t("net")}
            </Button>
            <Button
              type="button"
              size="sm"
              variant={kind === "gross" ? "primary" : "secondary"}
              onClick={() => updatePay({ kind: "gross" })}
            >
              <Calculator aria-hidden /> {t("gross")}
            </Button>
          </div>
          <details className="group rounded-lg border border-border bg-surface">
            <summary className="flex cursor-pointer list-none items-center gap-3 p-4">
              <SlidersHorizontal aria-hidden className="size-5 text-brand" />
              <span className="grow">
                <span className="block font-medium">{t("more")}</span>
                <span className="block text-sm text-muted">{t("moreNote")}</span>
              </span>
              <ChevronDown aria-hidden className="size-4 transition group-open:rotate-180" />
            </summary>
            <div className="space-y-5 border-t border-border p-4">
              <Field label={t("bonus")} optional error={errors.bonus_annual} hint={t("bonusHint")}>
                <Input
                  inputMode="decimal"
                  dir="ltr"
                  value={payInput(bonusText, locale)}
                  onChange={(event) => updatePay({ bonusText: event.target.value })}
                />
              </Field>
              <BenefitPicker value={benefits} onChange={setBenefits} />
              <Field label={t("payDelay")} optional>
                <Chips
                  name="delay"
                  label={t("payDelay")}
                  value={delay}
                  onChange={setDelay}
                  options={[
                    { value: "never", label: t("never") },
                    { value: "sometimes", label: t("sometimes") },
                    { value: "often", label: t("often") },
                  ]}
                />
              </Field>
              <PayMonth value={payMonth} onChange={setPayMonth} locale={locale} />
            </div>
          </details>
        </fieldset>
      ) : null}

      {step === 2 ? (
        <div className="space-y-4">
          <dl className="grid gap-2 rounded-lg border border-border bg-surface p-4 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-muted">{t("role")}</dt>
              <dd className="font-medium">{role?.label}</dd>
            </div>
            <div>
              <dt className="text-muted">{t("location")}</dt>
              <dd className="font-medium">
                {locations.find((l) => l.id === location)?.[locale === "fa" ? "name_fa" : "name_en"]}
              </dd>
            </div>
            <div>
              <dt className="text-muted">{t("experience")}</dt>
              <dd className="font-medium">{bandText(experience, locale)}</dd>
            </div>
            <div>
              <dt className="text-muted">{t("payPeriod")}</dt>
              <dd className="font-medium">{t(period)}</dd>
            </div>
            <div>
              <dt className="text-muted">{t("period")}</dt>
              <dd className="font-medium">{payMonth ? monthLabel(payMonth, locale) : t("thisMonth")}</dd>
            </div>
            <div>
              <dt className="text-muted">{kind === "net" ? t("net") : t("gross")}</dt>
              <dd className="font-medium tabular-nums">
                {parsed ? number.format(parsed) : "—"} {unitLabel}
              </dd>
            </div>
            {bonus !== null ? (
              <div>
                <dt className="text-muted">{t("bonus")}</dt>
                <dd className="font-medium tabular-nums">
                  {number.format(bonus / factor)} {unitLabel}
                </dd>
              </div>
            ) : null}
            {Object.values(benefits).some(Boolean) ? (
              <div className="sm:col-span-2">
                <dt className="text-muted">{t("benefits")}</dt>
                <dd className="font-medium">
                  {Object.keys(benefits)
                    .filter((b) => benefits[b])
                    .map((b) => t(`benefit.${b}` as never))
                    .join(locale === "fa" ? "، " : ", ")}
                </dd>
              </div>
            ) : null}
          </dl>
          {pending.map((w) => (
            <Alert key={w.code} tone="warning" title={t("unitQuestion")} role="alert">
              <p>
                {w.question === "unit" || w.question === "period" || w.question === "net_gross"
                  ? t(`q.${w.question}`)
                  : (w.detail_fa ?? w.message_fa)}
              </p>
              <ul className="mt-3 flex flex-wrap gap-2">
                {(w.candidates ?? []).map((c) => {
                  const next = correction(c.label);
                  if (!next) return null;
                  return (
                    <li key={c.label}>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        onClick={() => applyCandidate(next)}
                      >
                        {(t as unknown as (key: string, values: Record<string, string>) => string)(
                          `candidate.${c.label}`,
                          { value: number.format(next.toman) },
                        )}
                      </Button>
                    </li>
                  );
                })}
              </ul>
              <div className="mt-3 flex flex-wrap gap-3">
                <Button type="button" size="sm" onClick={() => setConfirmed(true)} disabled={busy || confirmed}>
                  {confirmed ? t("verified") : t("unitIsRight")}
                </Button>
              </div>
            </Alert>
          ))}
          <p className="text-sm text-muted">{tm("whyAnonBody")}</p>
          <p className="text-sm text-muted">{t("delay")}</p>
        </div>
      ) : null}

      <div className="flex justify-between gap-3">
        <Button type="button" variant="ghost" disabled={step === 0 || busy} onClick={edit}>
          <ArrowLeft aria-hidden className="rtl:rotate-180" /> {tc("back")}
        </Button>
        <Button type="submit" loading={busy} disabled={step === 2 && pending.length > 0 && !confirmed}>
          {step < 2 ? tc("next") : tc("submit")}
        </Button>
      </div>
    </form>
  );
}
