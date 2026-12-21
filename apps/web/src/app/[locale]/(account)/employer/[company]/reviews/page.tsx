import { Button } from "@resana/ui/button";
import { EmptyState } from "@resana/ui/empty-state";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { ReplyBox, type Reply } from "@/components/employer/reply-box";
import { InterviewCard, ReviewCard } from "@/components/review-card";
import { call, unwrap } from "@/lib/api";
import { employerPage } from "@/lib/employer";
import type { Interview, Review } from "@/lib/types";

type Item = (Review | Interview) & { kind: "review" | "interview"; reply: Reply | null; answered: boolean };
type S = Promise<Record<string, string | string[] | undefined>>;

export default async function EmployerReviews({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; company: string }>;
  searchParams: S;
}) {
  const { locale, company } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("employer");
  const { page } = await employerPage(company);
  const raw = (await searchParams).status;
  const status = (Array.isArray(raw) ? raw[0] : raw) === "all" ? "all" : "unanswered";
  const r = await call<{ items: Item[] }>(`/v1/employer/companies/${page.id}/reviews?status=${status}&limit=50`, {
    auth: true,
  });
  const items = unwrap(r).items;
  const settings = await call<{ response_signature: string | null }>("/v1/employer/settings", { auth: true });
  const signature = unwrap(settings).response_signature ?? "";
  return (
    <div className="space-y-4">
      <div className="flex gap-2" role="group" aria-label={t("reviewQueue")}>
        <Button asChild size="sm" variant={status === "unanswered" ? "primary" : "secondary"}>
          <AppLink href={`/employer/${page.id}/reviews`}>{t("unanswered")}</AppLink>
        </Button>
        <Button asChild size="sm" variant={status === "all" ? "primary" : "secondary"}>
          <AppLink href={`/employer/${page.id}/reviews?status=all`}>{t("allReviews")}</AppLink>
        </Button>
      </div>
      {items.length === 0 ? (
        <EmptyState compact product="shafaf" title={t("queueEmpty")} />
      ) : (
        <ul className="space-y-6">
          {items.map((item) => (
            <li key={item.id} className="space-y-2">
              {item.kind === "review" ? (
                <ReviewCard review={item as Review} locale={lang} permalink={false} />
              ) : (
                <InterviewCard item={item as Interview} locale={lang} permalink={false} />
              )}
              <ReplyBox
                companyId={page.id}
                kind={item.kind}
                targetId={item.id}
                reply={item.reply}
                defaultSignature={signature}
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
