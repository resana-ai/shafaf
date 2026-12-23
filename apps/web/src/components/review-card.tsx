import { Badge } from "@resana/ui/badge";
import { getTranslations } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { RatingValue } from "@/components/rating";
import { ReviewActions } from "@/components/review-actions";
import { digits, RATING_KEYS, bandText } from "@/lib/format";
import type { Interview, Review } from "@/lib/types";

type Reply = NonNullable<Review["response"]> & {
  hidden?: boolean;
  label_fa?: string;
  body?: string;
  edited?: boolean;
  responded_to_older_version?: boolean;
};

export async function EmployerReply({ reply }: { reply: Reply }) {
  const t = await getTranslations("company");
  if (reply.hidden) return <p className="rounded-md bg-surface-2 p-3 text-sm text-muted">{t("replyRemoved")}</p>;
  return (
    <aside aria-label={t("official")} className="rounded-md border-s-4 border-brand bg-surface-2 p-3 text-sm">
      <p className="mb-1 flex flex-wrap items-center gap-2 font-semibold">
        {t("official")}
        {reply.edited ? <Badge>{t("edited")}</Badge> : null}
        {reply.responded_to_older_version ? <Badge tone="warning">{t("olderVersion")}</Badge> : null}
      </p>
      <p className="whitespace-pre-line">{reply.body ?? reply.text}</p>
      {reply.signature ? <p className="mt-1 text-muted">— {reply.signature}</p> : null}
      <ReviewActions kind="response" id={reply.id} />
    </aside>
  );
}

/** One published review, as a reader sees it: a season, never a time; no author, ever. */
export async function ReviewCard({
  review,
  locale,
  permalink = true,
}: {
  review: Review;
  locale: "fa" | "en";
  permalink?: boolean;
}) {
  const t = await getTranslations("company");
  const tf = await getTranslations("families");
  const tr = await getTranslations("rating");
  const overall = review.ratings.overall;
  const family = review.role_family
    ? (() => {
        try {
          return tf(review.role_family);
        } catch {
          return review.role_family;
        }
      })()
    : null;
  return (
    <article
      id={review.id}
      className="space-y-3 rounded-lg border border-border bg-surface p-4"
      aria-labelledby={`${review.id}-h`}
    >
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {typeof overall === "number" ? <RatingValue value={overall} locale={locale} /> : null}
        <h3 id={`${review.id}-h`} className="font-semibold">
          {review.employment_status === "current"
            ? t("current")
            : review.employment_status === "former"
              ? t("former")
              : t("anonymousReview")}
          {family ? ` · ${family}` : ""}
        </h3>
        <span className="text-sm text-muted">{review.season}</span>
        {review.verified ? <Badge tone="success">{t("verified")}</Badge> : null}
        {review.edited ? <Badge>{t("edited")}</Badge> : null}
        {review.solicited ? <Badge tone="warning">{t("solicited")}</Badge> : null}
      </header>
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="font-semibold text-success-fg">{t("pros")}</dt>
          <dd className="whitespace-pre-line">{review.pros}</dd>
        </div>
        <div>
          <dt className="font-semibold text-danger-fg">{t("cons")}</dt>
          <dd className="whitespace-pre-line">{review.cons}</dd>
        </div>
        {review.advice ? (
          <div className="sm:col-span-2">
            <dt className="font-semibold">{t("advice")}</dt>
            <dd className="whitespace-pre-line">{review.advice}</dd>
          </div>
        ) : null}
      </dl>
      <p className="flex flex-wrap gap-x-4 text-xs text-muted">
        {RATING_KEYS.filter((k) => k !== "overall" && typeof review.ratings[k] === "number").map((k) => (
          <span key={k} className="tabular-nums">
            {tr(k as never)} {digits(review.ratings[k] as number, locale)}
          </span>
        ))}
      </p>
      {review.response ? <EmployerReply reply={review.response as Reply} /> : null}
      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2 text-sm text-muted">
        <span>{review.helpful ? `${t("helpful")}: ${bandText(review.helpful, locale)}` : ""}</span>
        <span className="flex items-center gap-3">
          {permalink ? (
            <AppLink href={`/reviews/${review.id}`} className="underline">
              {t("permalink")}
            </AppLink>
          ) : null}
          <ReviewActions kind="review" id={review.id} />
        </span>
      </footer>
    </article>
  );
}

export async function InterviewCard({
  item,
  locale,
  permalink = true,
}: {
  item: Interview & {
    response?: Review["response"];
    verified?: boolean;
    helpful?: string | null;
    edited?: boolean;
    salary_discussed_at_stage?: string | null;
  };
  locale: "fa" | "en";
  permalink?: boolean;
}) {
  const t = await getTranslations("company");
  return (
    <article
      id={item.id}
      className="space-y-3 rounded-lg border border-border bg-surface p-4"
      aria-labelledby={`${item.id}-h`}
    >
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h3 id={`${item.id}-h`} className="font-semibold">
          {t(`outcome.${item.outcome}` as never)}
        </h3>
        <span className="text-sm text-muted">{item.season}</span>
        {item.verified ? <Badge tone="success">{t("verified")}</Badge> : null}
        {item.edited ? <Badge>{t("edited")}</Badge> : null}
      </header>
      <dl className="grid gap-3 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-muted">{t("difficulty")}</dt>
          <dd className="tabular-nums font-medium">
            {digits(item.difficulty, locale)} / {digits(5, locale)}
          </dd>
        </div>
        <div>
          <dt className="text-muted">{t("duration")}</dt>
          <dd className="font-medium">{bandText(item.duration_band, locale)}</dd>
        </div>
        <div>
          <dt className="text-muted">{t("stages")}</dt>
          <dd className="font-medium">{item.stages.map((s) => t(`stage.${s}` as never)).join(" › ")}</dd>
        </div>
      </dl>
      {item.questions.length ? (
        <div className="text-sm">
          <p className="font-semibold">{t("questions")}</p>
          <ul className="list-disc ps-5">
            {item.questions.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {item.description ? <p className="whitespace-pre-line text-sm">{item.description}</p> : null}
      {item.salary_discussed_at_stage ? (
        <p className="text-sm text-muted">
          {t("salaryDiscussed", { stage: t(`stage.${item.salary_discussed_at_stage}` as never) })}
        </p>
      ) : null}
      {item.response ? <EmployerReply reply={item.response as Reply} /> : null}
      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2 text-sm text-muted">
        <span>{item.helpful ? `${t("helpful")}: ${bandText(item.helpful, locale)}` : ""}</span>
        <span className="flex items-center gap-3">
          {permalink ? (
            <AppLink href={`/interviews/${item.id}`} className="underline">
              {t("permalink")}
            </AppLink>
          ) : null}
          <ReviewActions kind="interview" id={item.id} />
        </span>
      </footer>
    </article>
  );
}
