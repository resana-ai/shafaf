import { getTranslations } from "next-intl/server";
import { digits, RATING_KEYS } from "@/lib/format";

/** The rating as text first («★ ۳٫۹ از ۵»): a star glyph never carries the meaning alone. */
export function RatingValue({
  value,
  locale,
  size = "md",
}: {
  value: number;
  locale: "fa" | "en";
  size?: "md" | "lg";
}) {
  const text = digits(
    value.toLocaleString(locale === "fa" ? "fa-IR" : "en", { maximumFractionDigits: 1, minimumFractionDigits: 1 }),
    locale,
  );
  return (
    <span
      className={`inline-flex items-baseline gap-1 tabular-nums ${size === "lg" ? "text-4xl font-extrabold" : "font-semibold"}`}
    >
      <span aria-hidden className="text-warning">
        ★
      </span>
      {text}
    </span>
  );
}

/** The six sub-ratings as labelled bars (the number is always printed beside the bar). */
export async function RatingBars({ ratings, locale }: { ratings: Record<string, unknown>; locale: "fa" | "en" }) {
  const t = await getTranslations("rating");
  const rows = RATING_KEYS.filter((key) => key !== "overall" && typeof ratings[key] === "number");
  if (!rows.length) return null;
  return (
    <ul className="grid gap-x-8 gap-y-3 sm:grid-cols-2" aria-label={t("overall")}>
      {rows.map((key) => {
        const value = ratings[key] as number;
        return (
          <li key={key} className="space-y-1">
            <div className="flex items-baseline justify-between text-sm">
              <span>{t(key)}</span>
              <span className="tabular-nums font-medium">{digits(value.toFixed(1), locale)}</span>
            </div>
            <div role="presentation" className="h-2 overflow-hidden rounded-full bg-surface-2">
              <div className="h-full rounded-full bg-brand" style={{ width: `${Math.round((value / 5) * 100)}%` }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** The star distribution (shown from ten reviews); a table accompanies it. */
export async function StarDistribution({
  distribution,
  locale,
}: {
  distribution: Record<string, number>;
  locale: "fa" | "en";
}) {
  const t = await getTranslations("company");
  const total = Object.values(distribution).reduce((a, b) => a + b, 0) || 1;
  return (
    <figure className="space-y-1">
      <figcaption className="text-sm font-medium">{t("distribution")}</figcaption>
      <ol className="space-y-1" aria-label={t("distribution")}>
        {[5, 4, 3, 2, 1].map((stars) => {
          const share = (distribution[String(stars)] ?? 0) / total;
          return (
            <li key={stars} className="grid grid-cols-[3rem_1fr_3.5rem] items-center gap-2 text-sm">
              <span className="tabular-nums">{digits(stars, locale)} ★</span>
              <span role="presentation" className="h-2 overflow-hidden rounded-full bg-surface-2">
                <span className="block h-full bg-brand" style={{ width: `${Math.round(share * 100)}%` }} />
              </span>
              <span className="tabular-nums text-muted">{digits(`${Math.round(share * 100)}%`, locale)}</span>
            </li>
          );
        })}
      </ol>
    </figure>
  );
}
