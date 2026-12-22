import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { FxCalculator } from "@/components/calc/calculators";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("calc");
  return { title: t("fx"), description: t("fxLead"), alternates: { canonical: "/calculator/fx" } };
}

export default async function FxPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <FxCalculator locale={locale === "en" ? "en" : "fa"} />;
}
