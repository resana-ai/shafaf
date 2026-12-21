import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { SalaryWizard } from "@/components/forms/salary-wizard";
import { SuggestRole } from "@/components/forms/suggest-role";
import { loadLocations, loadRole } from "@/lib/data";

type S = Promise<Record<string, string | string[] | undefined>>;
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

export default async function ContributeSalary({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: S;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const sp = await searchParams;
  const t = await getTranslations("contribute");
  const [locations, role] = await Promise.all([
    loadLocations(),
    first(sp.role) ? loadRole(first(sp.role) as string) : Promise.resolve(null),
  ]);
  const location = first(sp.location);
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageHeader title={t("salary")} description={t("salaryBody")} />
      <SalaryWizard
        locale={lang}
        locations={locations}
        initialRole={
          role ? { id: role.id, slug: role.slug, label: lang === "fa" ? role.title_fa : role.title_en } : null
        }
        initialLocation={location && locations.some((l) => l.id === location) ? location : undefined}
      />
      <SuggestRole initialTitle={first(sp.suggest_role) ?? ""} />
    </div>
  );
}
