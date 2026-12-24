import { formatDate } from "@resana/ui/format";
import { bandText, digits, range } from "./format";
import type { SalaryCell } from "./types";

type Locale = "fa" | "en";
type Theme = "dark" | "light" | "auto";

const DARK = "--c:#090909;--s:#121212;--b:#2b2b2b;--t:#f6f6f6;--m:#ababab";
const LIGHT = "--c:#ffffff;--s:#f6f6f6;--b:#dedede;--t:#121212;--m:#5c5c5c";

const escape = (text: string) => text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** The address of the card, and the code a website pastes to show it. */
export function cardPath(locale: Locale, role: string, segment: string): string {
  return `${locale === "en" ? "/en" : ""}/embed/salaries/${encodeURIComponent(role)}/${encodeURIComponent(segment || "iran")}`;
}

export function cardCode(base: string, path: string, title: string): string {
  return `<iframe src="${escape(new URL(path, base).href)}" title="${escape(title)}" width="100%" height="230" style="border:0;max-width:480px" loading="lazy"></iframe>`;
}

/**
 * The pay range as a page of its own, for a frame on another website: no script, no cookie, no visitor data.
 * It shows what every visitor of Shafaf sees (the rounded median range), with its place, sample size and date,
 * because a number without them would say more than the data does.
 */
export function payCard(input: {
  cell: SalaryCell | null;
  title: string;
  place: string;
  link: string;
  locale: Locale;
  theme: Theme;
}): string {
  const { cell, title, place, link, locale, theme } = input;
  const fa = locale === "fa";
  const band = cell?.status === "ok" ? cell.p50_range : undefined;
  // a cell of a coarser level answers for a place with too little data: the card names the place it really is about
  const about = cell && band ? (fa ? cell.location.name_fa : cell.location.name_en) : place;
  const facts =
    cell && band
      ? [
          cell.pay === "net" ? (fa ? "خالص ماهانه" : "Net, per month") : fa ? "ناخالص ماهانه" : "Gross, per month",
          cell.basis === "real" ? (fa ? "به پول امروز" : "In today’s money") : fa ? "مبلغ همان زمان" : "As paid then",
          cell.n_bucket ? `${fa ? "حجم نمونه" : "Sample size"}: ${bandText(cell.n_bucket, locale)}` : "",
          cell.published_at
            ? `${fa ? "انتشار" : "Published"}: ${digits(formatDate(cell.published_at, locale), locale)}`
            : "",
        ].filter(Boolean)
      : [];
  const colours =
    theme === "auto"
      ? `:root{${LIGHT}}@media(prefers-color-scheme:dark){:root{${DARK}}}`
      : `:root{${theme === "light" ? LIGHT : DARK}}`;
  return `<!doctype html>
<html lang="${locale}" dir="${fa ? "rtl" : "ltr"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>${escape(`${title} — ${about}`)}</title>
<style>${colours}*{box-sizing:border-box;margin:0}body{font:14px/1.7 Estedad,Sora,Vazirmatn,system-ui,sans-serif;background:var(--c);color:var(--t)}
main{border:1px solid var(--b);border-radius:14px;background:var(--s);padding:16px 18px;min-height:210px;display:flex;flex-direction:column;gap:8px}
h1{font-size:15px;font-weight:600}h1 span,li,small{color:var(--m)}h1 span{font-weight:400}.v{font-size:22px;font-weight:700;line-height:1.5}
ul{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:2px 16px;font-size:12.5px}a{margin-top:auto;color:inherit;font-size:13px;text-underline-offset:4px}a:focus-visible{outline:2px solid var(--t);outline-offset:3px;border-radius:4px}</style></head>
<body><main><h1>${escape(title)} <span>${escape(about)}</span></h1>
${
  cell && band
    ? `<p class="v">${escape(range(band.min, band.max, band.currency, locale))}</p><small>${fa ? "بازهٔ میانهٔ حقوق گزارش‌شده" : "Range of the median reported pay"}</small><ul>${facts.map((f) => `<li>${escape(f)}</li>`).join("")}</ul>`
    : `<p>${fa ? "برای این انتخاب هنوز دادهٔ کافی برای انتشار نیست." : "There is not enough data to publish a figure here yet."}</p>`
}
<a href="${escape(link)}" target="_blank" rel="noopener">${fa ? "منبع و روش محاسبه در شفاف" : "Source and method on Shafaf"}</a></main></body></html>`;
}
