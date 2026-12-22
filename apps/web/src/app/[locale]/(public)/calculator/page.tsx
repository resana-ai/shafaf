import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { NetGrossCalculator } from "@/components/calc/calculators";
import { jalaliNow } from "@/lib/format";
import { OfferComparison } from "@/components/workbench";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("calc");
  return { title: t("netGross"), description: t("netGrossLead"), alternates: { canonical: "/calculator" } };
}

export default async function NetGrossPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <>
      <NetGrossCalculator locale={locale === "en" ? "en" : "fa"} currentYear={jalaliNow().year} />
      <div id="compare">
        <OfferComparison fa={locale === "fa"} />
      </div>
    </>
  );
}
