import { PenLine, Search } from "lucide-react";
import { Button } from "@resana/ui/button";
import { EmptyState } from "@resana/ui/empty-state";
import { CursorPager } from "@resana/ui/pagination";
import { NativeSelect } from "@resana/ui/select";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { param } from "@/components/notice";
import { ReviewCard } from "@/components/review-card";
import { call } from "@/lib/api";
import { loadCompany, TAGS } from "@/lib/data";
import { FAMILY_IDS, mayDisplayJobDetails } from "@/lib/format";
import type { Page, Review } from "@/lib/types";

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
  return {
    title: `${t("reviews")} — ${name}`,
    alternates: { canonical: `/companies/${slug}/reviews` },
    robots: company ? undefined : { index: false },
  };
}

export default async function ReviewsPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; slug: string }>;
  searchParams: S;
}) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const sp = await searchParams;
  const company = await loadCompany(slug);
  if (!company) notFound();
  const t = await getTranslations("company");
  const tc = await getTranslations("common");
  const tf = await getTranslations("families");
  const sort = param(sp, "sort") ?? "newest";
  const small = !mayDisplayJobDetails(company.size_band);
  const status = small ? "" : (param(sp, "employment_status") ?? "");
  const family = small ? "" : (param(sp, "role_family") ?? "");
  const season = param(sp, "season") ?? "";
  const cursor = param(sp, "cursor");
  const query = new URLSearchParams({ sort, limit: "20" });
  if (status) query.set("employment_status", status);
  if (family) query.set("role_family", family);
  if (/^1[34]\d{2}-[1-4]$/.test(season)) query.set("season", season);
  if (cursor) query.set("cursor", cursor);
  const r = await call<Page<Review>>(`/v1/companies/${company.slug}/reviews?${query}`, {
    tags: [TAGS.reviews(company.slug)],
  });
  const page = r.data ?? { items: [], next_cursor: null };
  const keep = new URLSearchParams();
  for (const [key, value] of [
    ["sort", sort],
    ["employment_status", status],
    ["role_family", family],
    ["season", season],
  ])
    if (value) keep.set(key as string, value as string);
  const next = page.next_cursor ? `?${new URLSearchParams([...keep, ["cursor", page.next_cursor]])}` : null;
  return (
    <div className="space-y-4">
      <form
        method="get"
        role="search"
        aria-label={t("filters")}
        className="flex flex-wrap items-end gap-3 rounded-lg border border-border bg-surface p-3"
      >
        <label className="space-y-1 text-sm">
          <span className="block text-muted">{t("sortLabel")}</span>
          <NativeSelect name="sort" defaultValue={sort}>
            {(["newest", "helpful", "rating_high", "rating_low"] as const).map((s) => (
              <option key={s} value={s}>
                {t(`sort.${s}`)}
              </option>
            ))}
          </NativeSelect>
        </label>
        {!small ? (
          <>
            <label className="space-y-1 text-sm">
              <span className="block text-muted">{t("employmentStatus")}</span>
              <NativeSelect name="employment_status" defaultValue={status}>
                <option value="">{t("all")}</option>
                <option value="current">{t("current")}</option>
                <option value="former">{t("former")}</option>
              </NativeSelect>
            </label>
            <label className="space-y-1 text-sm">
              <span className="block text-muted">{t("roleFamily")}</span>
              <NativeSelect name="role_family" defaultValue={family}>
                <option value="">{t("all")}</option>
                {FAMILY_IDS.map((f) => (
                  <option key={f} value={f}>
                    {tf(f as never)}
                  </option>
                ))}
              </NativeSelect>
            </label>
          </>
        ) : null}
        <Button type="submit" size="sm">
          <Search aria-hidden /> {tc("search")}
        </Button>
      </form>
      <p className="text-sm text-muted">{small ? t("smallCompanyNote") : t("groupNote")}</p>
      {page.items.length === 0 ? (
        <EmptyState
          product="shafaf"
          title={t("noReviews")}
          actions={
            <Button asChild>
              <a href={`/contribute/review?company=${company.slug}`}>
                <PenLine aria-hidden /> {t("writeReview")}
              </a>
            </Button>
          }
        />
      ) : (
        <ul className="space-y-4">
          {page.items.map((review) => (
            <li key={review.id}>
              <ReviewCard review={review} locale={lang} />
            </li>
          ))}
        </ul>
      )}
      <CursorPager
        prevLabel={tc("back")}
        nextLabel={tc("next")}
        prevHref={
          cursor
            ? `/${locale === "en" ? "en/" : ""}companies/${company.slug}/reviews${keep.size ? `?${keep}` : ""}`
            : null
        }
        nextHref={next ? `/${locale === "en" ? "en/" : ""}companies/${company.slug}/reviews${next}` : null}
      />
    </div>
  );
}
