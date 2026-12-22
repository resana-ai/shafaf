import { CopilotReview } from "@/components/copilot-review";
import { copilotContext } from "@/lib/copilot";
import {
  BookOpenText,
  Building2,
  ChartNoAxesCombined,
  Coins,
  Eye,
  ListChecks,
  MessageSquareMore,
  PenLine,
  Settings2,
  ShieldCheck,
} from "lucide-react";
import { Link as BoardLink } from "@/i18n/navigation";
import { ProductFigure } from "@/components/product-figure";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { Stat } from "@resana/ui/stat";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { AccountActions } from "@/components/me/account-actions";
import { call, unwrap } from "@/lib/api";
import { day, digits } from "@/lib/format";
import { getSession } from "@/lib/session";
import type { MyAccess, MyContributions } from "@/lib/types";

export default async function MePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("me");
  const session = await getSession();
  const [access, mine] = await Promise.all([
    call<MyAccess>("/v1/me/access", { auth: true }).then(unwrap),
    call<MyContributions>("/v1/me/contributions", { auth: true }).then(unwrap),
  ]);
  const full = access.level === "full";
  return (
    <div className="space-y-8">
      <div className="workspace-intro">
        <PageHeader title={t("title")} description={session?.name} />
        <ProductFigure panel />
      </div>
      <CopilotReview locale={locale} context={copilotContext(session?.org, session?.orgs)} />
      <nav className="board-actions" aria-label={locale === "fa" ? "دسترسی سریع" : "Quick actions"}>
        <BoardLink href="/calculator#compare">
          <ChartNoAxesCombined aria-hidden />
          {locale === "fa" ? "مقایسهٔ پیشنهادها" : "Compare offers"}
        </BoardLink>
        <BoardLink href="/salaries">
          <Coins aria-hidden />
          {locale === "fa" ? "حقوق‌ها" : "Salary data"}
        </BoardLink>
        <BoardLink href="/companies">
          <Building2 aria-hidden />
          {locale === "fa" ? "شرکت‌ها" : "Companies"}
        </BoardLink>
        <BoardLink href="/docs">
          <BookOpenText aria-hidden />
          {locale === "fa" ? "راهنما" : "Guide"}
        </BoardLink>
      </nav>
      <section aria-labelledby="acc" className="overview-strip">
        <h2 id="acc" className="sr-only">
          {t("access")}
        </h2>
        <Stat
          icon={<ShieldCheck aria-hidden />}
          label={t("access")}
          value={full ? t("accessOnShort") : t("accessOffShort")}
          hint={full && access.unlock_until ? `${t("accessOn")} ${day(access.unlock_until, lang)}` : t("accessOff")}
        />
        <Stat
          icon={<Eye aria-hidden />}
          label={t("viewsLeft")}
          value={access.daily_views_remaining === null ? "—" : digits(access.daily_views_remaining, lang)}
        />
        <Stat
          icon={<MessageSquareMore aria-hidden />}
          label={t("contributions")}
          value={digits(mine.salaries.length + mine.reviews.length + mine.interviews.length, lang)}
          hint={`${t("salaries")} ${digits(mine.salaries.length, lang)} · ${t("reviews")} ${digits(mine.reviews.length, lang)} · ${t("interviews")} ${digits(mine.interviews.length, lang)}`}
        />
      </section>
      <Card>
        <CardHeader>
          <CardTitle as="h2">{t("contributions")}</CardTitle>
          <CardDescription>{t("contributionsLead")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Button asChild size="sm">
            <AppLink href="/contribute">
              <PenLine aria-hidden /> {t("contributeMore")}
            </AppLink>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <AppLink href="/me/contributions">
              <ListChecks aria-hidden /> {t("contributions")}
            </AppLink>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <AppLink href="/me/settings">
              <Settings2 aria-hidden /> {t("settings")}
            </AppLink>
          </Button>
        </CardContent>
      </Card>
      <AccountActions firstJobAvailable={access.first_job_available} />
    </div>
  );
}
