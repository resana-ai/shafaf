import { Alert } from "@resana/ui/alert";
import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ClaimForm } from "@/components/employer/claim-form";
import { loadCompany } from "@/lib/data";
import { requireSession } from "@/lib/session";

export default async function ClaimPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("employer");
  const session = await requireSession();
  const raw = (await searchParams).company;
  const slug = Array.isArray(raw) ? raw[0] : raw;
  const company = slug ? await loadCompany(slug) : null;
  return (
    <div className="space-y-6">
      <PageHeader title={t("claim")} description={t("claimLead")} />
      {!session.org ? (
        <Alert tone="warning" role="status">
          {t("noOrg")}
        </Alert>
      ) : (
        <ClaimForm
          locale={lang}
          initialCompany={
            company
              ? {
                  id: company.id,
                  slug: company.slug,
                  label: lang === "fa" ? company.name_fa : (company.name_en ?? company.name_fa),
                }
              : null
          }
        />
      )}
    </div>
  );
}
