import { ExternalLink, Eye, MessageSquareReply, MessageSquareText, Percent, Timer } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { Stat } from "@resana/ui/stat";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { RatingValue } from "@/components/rating";
import { call } from "@/lib/api";
import { employerPage } from "@/lib/employer";
import { bandText, digits } from "@/lib/format";

interface Stats {
  views_total: number;
  review_count: number | null;
  review_count_bucket: string;
  reply_count: number | null;
  reply_rate: number | null;
  median_reply_hours: number | null;
  ratings: Record<string, number>;
}

export default async function EmployerOverview({ params }: { params: Promise<{ locale: string; company: string }> }) {
  const { locale, company } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("employer");
  const { page } = await employerPage(company);
  const stats = (await call<Stats>(`/v1/employer/companies/${page.id}/stats`, { auth: true })).data;
  const pct = (v: number | null) =>
    v === null ? "—" : digits(Math.round(v * 100), lang) + (lang === "fa" ? "٪" : "%");
  return (
    <div className="space-y-6">
      <section aria-label={t("stats")} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          icon={<Eye aria-hidden />}
          label={t("views")}
          value={stats ? digits(stats.views_total.toLocaleString(lang === "fa" ? "fa-IR" : "en"), lang) : "—"}
        />
        <Stat
          icon={<MessageSquareText aria-hidden />}
          label={t("reviewsCount")}
          value={bandText(stats?.review_count_bucket, lang)}
        />
        <Stat icon={<Percent aria-hidden />} label={t("replyRate")} value={pct(stats?.reply_rate ?? null)} />
        <Stat
          icon={<Timer aria-hidden />}
          label={t("medianReply")}
          value={stats?.median_reply_hours == null ? "—" : digits(stats.median_reply_hours, lang)}
        />
      </section>
      {typeof stats?.ratings.overall === "number" ? (
        <p className="flex items-center gap-2">
          {t("rating")}: <RatingValue value={stats.ratings.overall} locale={lang} size="lg" />
        </p>
      ) : null}
      <Card>
        <CardHeader>
          <CardTitle as="h2">{t("reviewQueue")}</CardTitle>
          <CardDescription>{t("neverAuthor")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Button asChild size="sm">
            <AppLink href={`/employer/${page.id}/reviews`}>
              <MessageSquareReply aria-hidden /> {t("unanswered")}
            </AppLink>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <AppLink href={`/companies/${page.slug}`}>
              <ExternalLink aria-hidden /> {t("publicPage")}
            </AppLink>
          </Button>
        </CardContent>
      </Card>
      {page.core_linked ? <Alert tone="info">{t("core")}</Alert> : null}
    </div>
  );
}
