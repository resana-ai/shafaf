import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { CalcTabs } from "@/components/calc/tabs";

export default async function CalculatorLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("calc");
  return (
    <div className="space-y-6">
      <PageHeader title={t("title")} description={t("lead")} />
      <CalcTabs />
      {children}
    </div>
  );
}
