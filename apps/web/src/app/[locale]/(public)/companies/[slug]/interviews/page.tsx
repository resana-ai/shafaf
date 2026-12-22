import { MessagesSquare } from "lucide-react";
import { Button } from "@resana/ui/button";
import { EmptyState } from "@resana/ui/empty-state";
import { CursorPager } from "@resana/ui/pagination";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { InterviewCard } from "@/components/review-card";
import { param } from "@/components/notice";
import { call } from "@/lib/api";
import { loadCompany, TAGS } from "@/lib/data";
import type { Interview, Page } from "@/lib/types";

type S = Promise<Record<string, string | string[] | undefined>>;
export const revalidate = 300;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const company = await loadCompany(slug);
  const t = await getTranslations({ locale, namespace: "company" });
  const name = company ? (locale === "fa" ? company.name_fa : (company.name_en ?? company.name_fa)) : "";
  return { title: `${t("interviews")} — ${name}`, alternates: { canonical: `/companies/${slug}/interviews` } };
}

export default async function InterviewsPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; slug: string }>;
  searchParams: S;
}) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const company = await loadCompany(slug);
  if (!company) notFound();
  const t = await getTranslations("company");
  const tc = await getTranslations("common");
  const cursor = param(await searchParams, "cursor");
  const r = await call<Page<Interview>>(
    `/v1/companies/${company.slug}/interviews?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
    { tags: [TAGS.company(company.slug)] },
  );
  const page = r.data ?? { items: [], next_cursor: null };
  const prefix = `/${locale === "en" ? "en/" : ""}companies/${company.slug}/interviews`;
  return (
    <div className="space-y-4">
      {page.items.length === 0 ? (
        <EmptyState
          product="shafaf"
          title={t("noInterviews")}
          actions={
            <Button asChild>
              <a href={`/contribute/interview?company=${company.slug}`}>
                <MessagesSquare aria-hidden /> {t("shareInterview")}
              </a>
            </Button>
          }
        />
      ) : (
        <ul className="space-y-4">
          {page.items.map((item) => (
            <li key={item.id}>
              <InterviewCard item={item} locale={lang} />
            </li>
          ))}
        </ul>
      )}
      <CursorPager
        prevLabel={tc("back")}
        nextLabel={tc("next")}
        prevHref={cursor ? prefix : null}
        nextHref={page.next_cursor ? `${prefix}?cursor=${encodeURIComponent(page.next_cursor)}` : null}
      />
    </div>
  );
}
