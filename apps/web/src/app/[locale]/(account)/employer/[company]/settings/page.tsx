import { SectionTitle } from "@resana/ui/section-title";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { notFound } from "next/navigation";
import { CompanyInfoForm, MembersManager, OrgSettingsForm } from "@/components/employer/settings-forms";
import { call, unwrap } from "@/lib/api";
import { loadLocations } from "@/lib/data";
import { employerPage } from "@/lib/employer";

export default async function EmployerSettings({ params }: { params: Promise<{ locale: string; company: string }> }) {
  const { locale, company } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("employer");
  const { page, session } = await employerPage(company);
  if (page.role !== "owner") notFound();
  const lang = locale === "en" ? "en" : "fa";
  const [members, org, places] = await Promise.all([
    call<{
      candidates: { user_id: string; name: string | null }[];
      items: { user_id: string; name: string | null; role: "owner" | "editor"; verification_method: string | null }[];
    }>(`/v1/employer/companies/${page.id}/members`, { auth: true }),
    call<{ notify_new_review: "instant" | "daily" | "off"; weekly_digest: boolean; response_signature: string | null }>(
      "/v1/employer/settings",
      { auth: true },
    ),
    loadLocations(),
  ]);
  const team = unwrap(members);
  return (
    <div className="space-y-10">
      <section aria-labelledby="info" className="space-y-3">
        <SectionTitle id="info" className="text-xl font-bold">
          {t("pageInfo")}
        </SectionTitle>
        <CompanyInfoForm
          companyId={page.id}
          version={page.version}
          initial={{ size_band: page.size_band, cities: page.cities, website_domain: page.website_domain }}
          coreLinked={page.core_linked}
          locale={lang}
          cityOptions={places
            .filter((l) => l.id.startsWith("city:"))
            .map((l) => ({ value: l.id.slice(5), label: lang === "fa" ? l.name_fa : l.name_en }))}
        />
      </section>
      <section aria-labelledby="mem" className="space-y-3">
        <SectionTitle id="mem" className="text-xl font-bold">
          {t("members")}
        </SectionTitle>
        <MembersManager companyId={page.id} members={team.items} candidates={team.candidates} self={session.id} />
      </section>
      <section aria-labelledby="not" className="space-y-3">
        <SectionTitle id="not" className="text-xl font-bold">
          {t("notifications")}
        </SectionTitle>
        <OrgSettingsForm initial={unwrap(org)} />
      </section>
    </div>
  );
}
