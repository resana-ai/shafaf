import { toLatinDigits } from "@resana/ui/format";

const powers: Record<string, number> = { میلیون: 6, m: 6, هزار: 3, k: 3, میلیارد: 9, b: 9 };

/** Convert a salary to whole rials or cents, without rounding the entered amount. */
export function salaryAmount(text: string, unit: "rial" | "toman" | "usd" | "eur"): number | null {
  const raw = toLatinDigits(text.trim()).replace("٫", ".").toLowerCase();
  const match = /^(\d+|\d{1,3}(?:[,،٬ \u00a0\u202f]\d{3})+)(?:\.(\d+))?\s*(میلیون|m|هزار|k|میلیارد|b)?$/.exec(raw);
  if (!match) return null;
  const places = (unit === "rial" ? 0 : unit === "toman" ? 1 : 2) + (powers[match[3] ?? ""] ?? 0);
  const whole = match[1]!.replace(/\D/g, "");
  const fraction = (match[2] ?? "").replace(/0+$/, "");
  if (fraction.length > places) return null;
  const value = Number(whole + fraction.padEnd(places, "0"));
  return Number.isSafeInteger(value) && value > 0 ? value : null;
}

/** A typed amount in any digits («۴۲٬۰۰۰٬۰۰۰», "42,000,000", "42m", «۴۲ میلیون») as an integer, or null. */
export function parseAmount(text: string): number | null {
  const latin = toLatinDigits(text)
    .replace(/[٬،,\s]/g, "")
    .replace(/٫/g, ".")
    .trim()
    .toLowerCase();
  if (!latin) return null;
  const match = /^(\d+(?:\.\d+)?)(میلیون|m|هزار|k|میلیارد|b)?$/.exec(latin);
  if (!match) return null;
  const factor = 10 ** (powers[match[2] ?? ""] ?? 0);
  const value = Math.round(Number(match[1]) * factor);
  return Number.isFinite(value) && value > 0 ? value : null;
}
