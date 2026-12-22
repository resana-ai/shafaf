import { PageHeader } from "@resana/ui/page-header";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { TakedownForm } from "@/components/forms/takedown-form";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("legal");
  return { title: t("title"), alternates: { canonical: "/legal/takedown" } };
}

export default async function TakedownPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("legal");
  const raw = (await searchParams).target;
  const target = (Array.isArray(raw) ? raw[0] : raw)?.slice(0, 200) ?? "";
  return (
    <div className="max-w-2xl space-y-4">
      <PageHeader title={t("title")} description={t("lead")} />
      <TakedownForm initialTarget={target} />
    </div>
  );
}
