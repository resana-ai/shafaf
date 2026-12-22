import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { ReviewCard } from "@/components/review-card";
import { call, optional } from "@/lib/api";
import type { Review } from "@/lib/types";

export const revalidate = 600;

const load = async (id: string) =>
  optional(await call<Review>(`/v1/reviews/${encodeURIComponent(id)}`, { tags: [`review:${id}`] }));

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; id: string }>;
}): Promise<Metadata> {
  const { locale, id } = await params;
  const review = await load(id);
  const t = await getTranslations({ locale, namespace: "company" });
  return { title: `${t("reviews")} — ${review?.company?.name_fa ?? ""}`, robots: { index: false, follow: true } };
}

export default async function ReviewPermalink({ params }: { params: Promise<{ locale: string; id: string }> }) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const review = await load(id);
  if (!review) notFound();
  const t = await getTranslations("company");
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {review.company ? (
        <p>
          <AppLink href={`/companies/${review.company.slug}/reviews`} className="underline">
            ← {review.company.name_fa}
          </AppLink>
        </p>
      ) : null}
      <ReviewCard review={review} locale={locale === "en" ? "en" : "fa"} permalink={false} />
      <p className="text-xs text-muted">{t("neverAuthor")}</p>
    </div>
  );
}
