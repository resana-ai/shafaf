"use client";

import {
  Baby,
  Banknote,
  BusFront,
  CalendarDays,
  Gift,
  GraduationCap,
  HandCoins,
  Home,
  HousePlus,
  PartyPopper,
  PieChart,
  ShieldPlus,
  ShoppingBasket,
  TrendingUp,
  Utensils,
  type LucideIcon,
} from "lucide-react";
import { Checkbox } from "@resana/ui/checkbox";
import { Label } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useTranslations } from "next-intl";
import { digits, jalaliNow, MONTHS_EN, MONTHS_FA } from "@/lib/format";

/** The names the API accepts (`BENEFITS` in schemas/salary.py); a test compares both lists. */
export const BENEFITS = [
  ["supplementary_insurance", ShieldPlus],
  ["bonus_eid", PartyPopper],
  ["severance", HandCoins],
  ["housing_allowance", Home],
  ["food_voucher", ShoppingBasket],
  ["child_allowance", Baby],
  ["performance_bonus", TrendingUp],
  ["equity", PieChart],
  ["loan", Banknote],
  ["transport", BusFront],
  ["meal", Utensils],
  ["remote_days", HousePlus],
  ["education_budget", GraduationCap],
] as const satisfies readonly (readonly [string, LucideIcon])[];

export type Benefits = Record<string, boolean | number>;

export function BenefitPicker({
  value,
  onChange,
  id = "b",
}: {
  value: Benefits;
  onChange: (value: Benefits) => void;
  id?: string;
}) {
  const t = useTranslations("form");
  return (
    <fieldset className="space-y-2">
      <legend className="flex items-center gap-1.5 text-sm font-medium">
        <Gift aria-hidden className="size-4 opacity-60" />
        {t("benefits")}
      </legend>
      <p className="text-xs text-muted">{t("benefitsHint")}</p>
      <div className="grid gap-2 sm:grid-cols-2">
        {BENEFITS.map(([name, Icon]) => (
          <div
            key={name}
            className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 has-[[data-state=checked]]:border-brand"
          >
            <Checkbox
              id={`${id}-${name}`}
              checked={!!value[name]}
              onCheckedChange={(on) => onChange({ ...value, [name]: on === true })}
            />
            <Icon aria-hidden className="size-4 text-brand" />
            <Label htmlFor={`${id}-${name}`}>{t(`benefit.${name}`)}</Label>
          </div>
        ))}
      </div>
    </fieldset>
  );
}

/** A Jalali month as two lists, this year and the years before it, and never a month to come. `empty` names "no month chosen". */
export function JalaliMonth({
  value,
  onChange,
  locale,
  label,
  hint,
  empty,
  years = 5,
  maxMonthsAgo,
}: {
  value: string;
  onChange: (value: string) => void;
  locale: "fa" | "en";
  label: string;
  hint?: string;
  empty?: string;
  years?: number;
  maxMonthsAgo?: number;
}) {
  const t = useTranslations("form");
  const now = jalaliNow();
  const [year = 0, month = 0] = value ? value.split("-").map(Number) : [];
  const names = locale === "fa" ? MONTHS_FA : MONTHS_EN;
  const oldest = maxMonthsAgo === undefined ? null : now.year * 12 + now.month - 1 - maxMonthsAgo;
  const firstYear = oldest === null ? now.year - years + 1 : Math.floor(oldest / 12);
  const first = (y: number) => (oldest !== null && y === firstYear ? (oldest % 12) + 1 : 1);
  const last = (y: number) => (y === now.year ? now.month : 12);
  const set = (y: number, m: number) => {
    const allowed = Math.max(first(y), Math.min(m, last(y)));
    onChange(`${y}-${String(allowed).padStart(2, "0")}`);
  };
  const listed = Array.from({ length: now.year - firstYear + 1 }, (_, back) => now.year - back);
  if (oldest === null && year && !listed.includes(year)) listed.push(year);
  return (
    <fieldset className="space-y-1.5">
      <legend className="flex items-center gap-1.5 text-sm font-medium">
        <CalendarDays aria-hidden className="size-4 opacity-60" />
        {label}
      </legend>
      <div className="flex gap-2">
        <NativeSelect
          aria-label={`${label}: ${t("year")}`}
          value={year || ""}
          onChange={(e) => (e.target.value ? set(Number(e.target.value), month || 1) : onChange(""))}
        >
          {empty ? <option value="">{empty}</option> : null}
          {listed.map((y) => (
            <option key={y} value={y}>
              {digits(y, locale)}
            </option>
          ))}
        </NativeSelect>
        {year ? (
          <NativeSelect
            aria-label={`${label}: ${t("month")}`}
            value={month}
            onChange={(e) => set(year, Number(e.target.value))}
          >
            {names.slice(first(year) - 1, last(year)).map((name, i) => (
              <option key={name} value={first(year) + i}>
                {name}
              </option>
            ))}
          </NativeSelect>
        ) : null}
      </div>
      {hint ? <p className="text-xs text-muted">{hint}</p> : null}
    </fieldset>
  );
}

/** The month of a pay: empty means this month. */
export function PayMonth({
  value,
  onChange,
  locale,
}: {
  value: string;
  onChange: (value: string) => void;
  locale: "fa" | "en";
}) {
  const t = useTranslations("form");
  return (
    <JalaliMonth
      value={value}
      onChange={onChange}
      locale={locale}
      label={t("period")}
      hint={t("periodHint")}
      empty={t("thisMonth")}
      maxMonthsAgo={36}
    />
  );
}
