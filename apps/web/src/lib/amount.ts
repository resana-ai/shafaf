/** A typed amount in any digits («۴۲٬۰۰۰٬۰۰۰», "42,000,000", "42m", «۴۲ میلیون») as an integer, or null. */
export function parseAmount(text: string): number | null {
  const latin = text
    .replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)))
    .replace(/[٬،,\s]/g, "")
    .replace(/٫/g, ".")
    .trim()
    .toLowerCase();
  if (!latin) return null;
  const match = /^(\d+(?:\.\d+)?)(میلیون|m|هزار|k|میلیارد|b)?$/.exec(latin);
  if (!match) return null;
  const factor = { میلیون: 1e6, m: 1e6, هزار: 1e3, k: 1e3, میلیارد: 1e9, b: 1e9 }[match[2] ?? ""] ?? 1;
  const value = Math.round(Number(match[1]) * factor);
  return Number.isFinite(value) && value > 0 ? value : null;
}
