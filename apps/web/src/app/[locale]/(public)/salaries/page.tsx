import { BriefcaseBusiness, Globe, Scale } from "lucide-react";
import { ProductFigure } from "@/components/product-figure";
import { ResultFilters } from "@/components/result-filters";
import { PageHeader } from "@resana/ui/page-header";
import { Button } from "@resana/ui/button";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { loadDirectory } from "@/lib/data";
import { salaryPath } from "@/lib/format";

export const revalidate = 300;

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("salaries");
  return { title: t("title"), description: t("lead"), alternates: { canonical: "/salaries" } };
}

export default async function SalariesIndex({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("salaries");
  const f = await getTranslations("families");
  const roles = await loadDirectory();
  const fa = locale === "fa";
  return (
    <div className="space-y-8">
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("lead")} />
        <ProductFigure panel links={["/salaries/remote", "/calculator"]} />
      </div>
      <div className="flex flex-wrap gap-3 text-sm">
        <Button asChild size="sm" variant="secondary">
          <AppLink href="/salaries/remote">
            <Globe aria-hidden /> {t("remoteTitle")}
          </AppLink>
        </Button>
        <Button asChild size="sm" variant="secondary">
          <AppLink href="/salaries/compare">
            <Scale aria-hidden /> {t("compareTitle")}
          </AppLink>
        </Button>
      </div>
      <ResultFilters
        fa={fa}
        title={fa ? "جست‌وجوی حقوق مشاغل" : "Explore salary data"}
        layout="groups"
        search={fa ? "نقش یا عنوان مشابه" : "Role or alternative title"}
        labels={[fa ? "گروه شغلی" : "Job family", fa ? "آمار" : "Data coverage"]}
        rows={roles.map((role) => {
          const family = role.family ?? "other";
          return {
            text: [role.title_fa, role.title_en, role.slug, ...(role.aliases ?? [])].join(" "),
            facets: [
              f.has(family) ? f(family) : family,
              role.has_data ? (fa ? "آمار دارد" : "With data") : fa ? "بدون آمار" : "No data shown",
            ],
          };
        })}
      >
        {roles.map((role) => (
          <li key={role.id}>
            <AppLink
              href={salaryPath(role.slug)}
              className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 hover:border-brand"
            >
              <BriefcaseBusiness aria-hidden className="size-4 shrink-0 opacity-60" />
              <span className="grow">{locale === "fa" ? role.title_fa : role.title_en}</span>
              {role.has_data ? <span aria-label={t("medianRange")} className="size-2 rounded-full bg-success" /> : null}
            </AppLink>
          </li>
        ))}
      </ResultFilters>
    </div>
  );
}
