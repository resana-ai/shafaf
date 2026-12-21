import { PageHeader } from "@resana/ui/page-header";
import { Badge } from "@resana/ui/badge";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { EmployerTabs } from "@/components/employer/tabs";
import { employerPage } from "@/lib/employer";

export default async function EmployerCompanyLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string; company: string }>;
}) {
  const { locale, company } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("employer");
  const { page } = await employerPage(company);
  return (
    <div>
      <PageHeader
        title={locale === "fa" ? page.name_fa : (page.name_en ?? page.name_fa)}
        meta={<Badge tone="success">{t(page.role)}</Badge>}
      />
      <EmployerTabs company={page.id} owner={page.role === "owner"} />
      {children}
    </div>
  );
}
