import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { InterviewCard } from "@/components/review-card";
import { call, optional } from "@/lib/api";
import type { Interview } from "@/lib/types";

export const revalidate = 600;

const load = async (id: string) =>
  optional(await call<Interview>(`/v1/interviews/${encodeURIComponent(id)}`, { tags: [`interview:${id}`] }));

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; id: string }>;
}): Promise<Metadata> {
  const { locale, id } = await params;
  const item = await load(id);
  const t = await getTranslations({ locale, namespace: "company" });
  return { title: `${t("interviews")} — ${item?.company?.name_fa ?? ""}`, robots: { index: false, follow: true } };
}

export default async function InterviewPermalink({ params }: { params: Promise<{ locale: string; id: string }> }) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const item = await load(id);
  if (!item) notFound();
  const t = await getTranslations("company");
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {item.company ? (
        <p>
          <AppLink href={`/companies/${item.company.slug}/interviews`} className="underline">
            ← {item.company.name_fa}
          </AppLink>
        </p>
      ) : null}
      <InterviewCard item={item} locale={locale === "en" ? "en" : "fa"} permalink={false} />
      <p className="text-xs text-muted">{t("neverAuthor")}</p>
    </div>
  );
}
