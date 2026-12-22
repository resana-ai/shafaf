import { PageHeader } from "@resana/ui/page-header";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Prose } from "@/components/prose";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("guidelines");
  return { title: t("title"), alternates: { canonical: "/guidelines" } };
}

export default async function GuidelinesPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("guidelines");
  return (
    <div className="space-y-4">
      <PageHeader title={t("title")} />
      <Prose text={t("body")} />
    </div>
  );
}
