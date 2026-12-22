import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { RealValueCalculator } from "@/components/calc/calculators";
import { jalaliNow } from "@/lib/format";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("calc");
  return { title: t("realValue"), description: t("realLead"), alternates: { canonical: "/calculator/real-value" } };
}

export default async function RealValuePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <RealValueCalculator locale={locale === "en" ? "en" : "fa"} currentMonth={jalaliNow().key} />;
}
