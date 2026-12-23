import { CopilotReview } from "@/components/copilot-review";
import { copilotContext } from "@/lib/copilot";
import { getSession } from "@/lib/session";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { JsonLd } from "@/components/json-ld";
import { SalaryView } from "@/components/salary-view";
import { loadLocations, loadRole } from "@/lib/data";
import { EXPERIENCE_BANDS, locationFromSegment, range } from "@/lib/format";
import { loadSalary } from "@/lib/salary";
import type { SalaryCell } from "@/lib/types";

type Search = Record<string, string | string[] | undefined>;
const first = (value: string | string[] | undefined) => (Array.isArray(value) ? value[0] : value);

export async function resolve(roleSlug: string, segment: string | undefined) {
  const role = await loadRole(roleSlug);
  if (!role) notFound();
  const locations = await loadLocations();
  const id = segment
    ? locationFromSegment(
        decodeURIComponent(segment),
        locations.map((l) => l.id),
      )
    : "country:ir";
  if (!id) notFound();
  const found = locations.find((l) => l.id === id);
  return { role, id, locations, name: { fa: found?.name_fa ?? "ایران", en: found?.name_en ?? "Iran" } };
}

/** The public page and its signed-in twin share this body; only the twin sends the visitor's token. */
export async function SalaryPageBody({
  locale,
  role,
  segment,
  auth,
  search = {},
}: {
  locale: "fa" | "en";
  role: string;
  segment?: string;
  auth: boolean;
  search?: Search;
}) {
  setRequestLocale(locale);
  const r = await resolve(role, segment);
  const basis = first(search.basis) === "nominal" ? "nominal" : "real";
  const pay = first(search.pay) === "gross" ? "gross" : "net";
  const experience = EXPERIENCE_BANDS.find((band) => band === first(search.experience)) ?? "all";
  const view = (
    <SalaryView
      role={r.role}
      location={r.id}
      locationName={locale === "fa" ? r.name.fa : r.name.en}
      cityNames={Object.fromEntries(
        r.locations.map((city) => [city.id, locale === "fa" ? city.name_fa : city.name_en]),
      )}
      locale={locale}
      auth={auth}
      experience={experience}
      basis={basis}
      pay={pay}
    />
  );
  if (auth) {
    const session = await getSession();
    return (
      <>
        <CopilotReview locale={locale} context={copilotContext(session?.org, session?.orgs)} roleSlug={r.role.slug} />
        {view}
      </>
    );
  }
  const data = await loadSalary({ role: r.role.slug, location: r.id, auth: false });
  const cell = data.cell as SalaryCell;
  const median =
    cell.status === "ok" && cell.p50_range ? Math.round((cell.p50_range.min + cell.p50_range.max) / 2 / 10) : null;
  return (
    <>
      {median ? (
        <JsonLd
          data={{
            "@context": "https://schema.org",
            "@type": "Occupation",
            name: locale === "fa" ? r.role.title_fa : r.role.title_en,
            occupationLocation: { "@type": "Place", name: locale === "fa" ? r.name.fa : r.name.en },
            estimatedSalary: {
              "@type": "MonetaryAmountDistribution",
              name: "median monthly net pay (inflation-adjusted)",
              currency: "IRT",
              duration: "P1M",
              median,
            },
          }}
        />
      ) : null}
      {view}
    </>
  );
}

export async function salaryMetadata(
  locale: string,
  roleSlug: string,
  segment: string | undefined,
  privateTwin: boolean,
): Promise<Metadata> {
  const role = await loadRole(roleSlug);
  if (!role) return {};
  const t = await getTranslations({ locale, namespace: "salaries" });
  const locations = await loadLocations();
  const id = segment
    ? locationFromSegment(
        decodeURIComponent(segment),
        locations.map((l) => l.id),
      )
    : "country:ir";
  const place = locations.find((l) => l.id === id);
  const title = locale === "fa" ? role.title_fa : role.title_en;
  const where = place ? (locale === "fa" ? place.name_fa : place.name_en) : locale === "fa" ? "ایران" : "Iran";
  let description = t("lead");
  if (!privateTwin && id) {
    const data = await loadSalary({ role: role.slug, location: id, auth: false });
    const cell = data.cell as SalaryCell;
    if (cell.status === "ok" && cell.p50_range)
      description = `${t("medianRange")}: ${range(cell.p50_range.min, cell.p50_range.max, cell.p50_range.currency, locale as "fa" | "en")}`;
  }
  return {
    title: `${t("title")}: ${title} — ${where}`,
    description,
    robots: privateTwin ? { index: false, follow: false } : undefined,
    alternates: privateTwin ? undefined : { canonical: `/salaries/${role.slug}${segment ? `/${segment}` : ""}` },
  };
}
