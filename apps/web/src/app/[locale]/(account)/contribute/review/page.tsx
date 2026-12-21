import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ReviewForm } from "@/components/forms/review-form";
import { loadCompany } from "@/lib/data";

type S = Promise<Record<string, string | string[] | undefined>>;
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

export default async function ContributeReview({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: S;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const slug = first((await searchParams).company);
  const company = slug ? await loadCompany(slug) : null;
  const t = await getTranslations("contribute");
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageHeader title={t("review")} description={t("reviewBody")} />
      <ReviewForm
        locale={lang}
        initialCompany={
          company
            ? {
                id: company.id,
                slug: company.slug,
                size_band: company.size_band,
                label: lang === "fa" ? company.name_fa : (company.name_en ?? company.name_fa),
              }
            : null
        }
      />
    </div>
  );
}
