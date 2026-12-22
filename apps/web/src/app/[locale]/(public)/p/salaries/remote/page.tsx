import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { RemotePageBody } from "@/components/remote-page";

type S = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("salaries");
  return {
    title: t("remoteTitle"),
    description: t("remoteBody"),
    robots: { index: false, follow: false },
    alternates: { canonical: "/salaries/remote" },
  };
}

export default async function Page({ params, searchParams }: { params: Promise<{ locale: string }>; searchParams: S }) {
  const { locale } = await params;
  return <RemotePageBody locale={locale === "en" ? "en" : "fa"} auth={true} search={await searchParams} />;
}
