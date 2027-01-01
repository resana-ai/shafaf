import { formatDate, formatNumber, localizeDigits, toLatinDigits, type Locale } from "@resana/ui/format";
import { isoToJalali, todayIsoInTehran } from "@resana/ui/jalali";

/** Rials on the wire, toman on screen (the spec's unit), in the visitor's digits. */
export function toman(rials: number | null | undefined, locale: Locale): string {
  if (rials === null || rials === undefined) return "—";
  return formatNumber(Math.round(rials / 10), locale);
}

/** A million-toman figure for tables and charts: «۴۵٫۵ م». */
export function millions(rials: number | null | undefined, locale: Locale): string {
  if (rials === null || rials === undefined) return "—";
  const value = rials / 10 / 1_000_000;
  return formatNumber(Math.round(value * 10) / 10, locale, { maximumFractionDigits: 1 });
}

function foreignAmount(cents: number, locale: Locale): string {
  return formatNumber(cents / 100, locale, { minimumFractionDigits: cents % 100 ? 2 : 0, maximumFractionDigits: 2 });
}

export function money(amount: number | null | undefined, currency: string, locale: Locale): string {
  if (amount === null || amount === undefined) return "—";
  if (currency === "IRR") return `${toman(amount, locale)} ${locale === "fa" ? "تومان" : "toman"}`;
  return `${foreignAmount(amount, locale)} ${currency}`;
}

export function range(min: number, max: number, currency: string, locale: Locale): string {
  const unit = currency === "IRR" ? (locale === "fa" ? "تومان" : "toman") : currency;
  const f = currency === "IRR" ? (x: number) => toman(x, locale) : (x: number) => foreignAmount(x, locale);
  return `${f(min)} – ${f(max)} ${unit}`;
}

export function digits(value: string | number, locale: Locale): string {
  return localizeDigits(value, locale);
}

/** A day as people of the page's language write it: «۴ دی ۱۴۰۵», "25 Dec 2026". */
export function day(value: string, locale: Locale): string {
  if (locale === "fa") return formatDate(value, "fa");
  return new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "Asia/Tehran" }).format(new Date(value));
}

export const MONTHS_FA = [
  "فروردین",
  "اردیبهشت",
  "خرداد",
  "تیر",
  "مرداد",
  "شهریور",
  "مهر",
  "آبان",
  "آذر",
  "دی",
  "بهمن",
  "اسفند",
] as const;
export const MONTHS_EN = [
  "Farvardin",
  "Ordibehesht",
  "Khordad",
  "Tir",
  "Mordad",
  "Shahrivar",
  "Mehr",
  "Aban",
  "Azar",
  "Dey",
  "Bahman",
  "Esfand",
] as const;

/** A Jalali month of the API («1405-10») in words: «دی ۱۴۰۵», "Dey 1405". Anything else stays as it is. */
export function monthLabel(value: string, locale: Locale): string {
  const match = /^(\d{4})-(\d{2})$/.exec(value);
  const name = match ? (locale === "fa" ? MONTHS_FA : MONTHS_EN)[Number(match[2]) - 1] : undefined;
  return match && name ? `${name} ${digits(match[1]!, locale)}` : digits(value, locale);
}

/** Leave separators in an editable salary untouched until the grouping and precision have been checked. */
export function payInput(text: string, locale: Locale): string {
  return digits(toLatinDigits(text), locale);
}

/** What stands in a number field: the page's digits, thousands kept apart. Words such as «۴۲ میلیون» stay as typed. */
export function typedNumber(text: string, locale: Locale): string {
  const plain = toLatinDigits(text).replace(/[٬,]/g, "");
  if (!/^\d+$/.test(plain)) return digits(text, locale);
  return digits(plain.replace(/\B(?=(\d{3})+$)/g, locale === "fa" ? "٬" : ","), locale);
}

/** The URL segment of a location, mirrored from the API's taxonomy. */
export function locationSegment(location: string): string {
  if (location === "remote_domestic") return "remote";
  if (location === "remote_international") return "remote-international";
  if (location.startsWith("city:")) return location.slice(5);
  if (location.startsWith("province:")) return `${location.slice(9)}-province`;
  return "";
}

export function salaryPath(role: string, location = "country:ir"): string {
  const segment = locationSegment(location);
  return segment ? `/salaries/${role}/${segment}` : `/salaries/${role}`;
}

export const RATING_KEYS = [
  "overall",
  "work_life",
  "management",
  "growth",
  "pay_fairness",
  "pay_timeliness",
  "job_security",
] as const;

export const SEASONS_FA = ["بهار", "تابستان", "پاییز", "زمستان"] as const;
export const SEASONS_EN = ["Spring", "Summer", "Autumn", "Winter"] as const;

/** «پاییز ۱۴۰۵» from the API's year and season (1-4). */
export function seasonLabel(year: number, season: number, locale: Locale): string {
  const names = locale === "fa" ? SEASONS_FA : SEASONS_EN;
  return `${names[(season - 1) % 4]} ${digits(year, locale)}`;
}

/** The API's role-location pair of a URL segment, checked against the known location ids. */
export function locationFromSegment(segment: string, known: string[]): string | null {
  if (segment === "iran") return "country:ir";
  const candidates =
    segment === "remote"
      ? ["remote_domestic"]
      : segment === "remote-international"
        ? ["remote_international"]
        : segment.endsWith("-province")
          ? [`province:${segment.slice(0, -9)}`]
          : [`city:${segment}`];
  return candidates.find((id) => known.includes(id)) ?? null;
}

export const EXPERIENCE_BANDS = ["0-1", "1-3", "3-5", "5-8", "8-12", "12+"] as const;

/** Mirrors the API's conservative policy for unrecognised or missing size bands. */
export function mayDisplayJobDetails(size: string | null | undefined): boolean {
  return ["20-49", "50-199", "200-999", "1000+"].includes(size ?? "");
}

/** Role families for the review filters and the forms. */
export const FAMILY_IDS = [
  "software",
  "data",
  "design",
  "product",
  "marketing",
  "sales",
  "finance",
  "hr",
  "operations",
  "engineering",
  "admin",
] as const;

/** The Jalali year and month of today in Tehran: 1405, 9 and «1405-09». */
export function jalaliNow(now: Date = new Date()): { year: number; month: number; key: string } {
  const j = isoToJalali(todayIsoInTehran(now));
  return { year: j.jy, month: j.jm, key: `${j.jy}-${String(j.jm).padStart(2, "0")}` };
}

/**
 * A published band in words, for either script: «25-49» as «۲۵ تا ۴۹» ("25 to 49"), «25-50%» as «۲۵ تا ۵۰٪»,
 * «50+» as «بیش از ۵۰», «2-4w» as «۲ تا ۴ هفته». A hyphen between digits would read backwards in right-to-left text.
 */
export function bandText(value: string | null | undefined, locale: Locale): string {
  if (!value) return "—";
  const units: Record<string, [string, string]> = { w: ["هفته", "weeks"], m: ["ماه", "months"], "%": ["٪", "%"] };
  const unit = (u: string | undefined) =>
    u ? (u === "%" ? units["%"]![locale === "fa" ? 0 : 1] : ` ${units[u]![locale === "fa" ? 0 : 1]}`) : "";
  const range = /^(\d+)-(\d+)(w|m|%)?$/.exec(value);
  if (range)
    return `${digits(range[1]!, locale)} ${locale === "fa" ? "تا" : "to"} ${digits(range[2]!, locale)}${unit(range[3])}`;
  const more = /^(\d+)\+(w|m|%)?$/.exec(value);
  if (more)
    return locale === "fa" ? `بیش از ${digits(more[1]!, locale)}${unit(more[2])}` : `${more[1]}+${unit(more[2])}`;
  const less = /^<(\d+)(w|m|%)?$/.exec(value);
  if (less) {
    if (locale === "fa") return `کمتر از ${digits(less[1]!, locale)}${unit(less[2])}`;
    const suffix = unit(less[2]);
    return `under ${less[1]}${less[1] === "1" ? suffix.replace(/s$/, "") : suffix}`;
  }
  const tail = /^(\d+)(w|m)\+$/.exec(value);
  if (tail)
    return locale === "fa"
      ? `بیش از ${digits(tail[1]!, locale)} ${units[tail[2]!]![0]}`
      : `${tail[1]}+ ${units[tail[2]!]![1]}`;
  return digits(value, locale);
}
