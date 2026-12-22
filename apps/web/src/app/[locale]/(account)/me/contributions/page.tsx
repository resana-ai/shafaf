import { Banknote, MessageSquareText, UsersRound } from "lucide-react";
import { ProductFigure } from "@/components/product-figure";
import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ContributionList } from "@/components/me/contribution-list";
import { call, unwrap } from "@/lib/api";
import type { MyContributions } from "@/lib/types";

export default async function ContributionsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("me");
  const mine = unwrap(await call<MyContributions>("/v1/me/contributions", { auth: true }));
  const groups = [
    { id: "salaries", title: t("salaries"), href: "/contribute/salary", Icon: Banknote, items: mine.salaries },
    { id: "reviews", title: t("reviews"), href: "/contribute/review", Icon: MessageSquareText, items: mine.reviews },
    {
      id: "interviews",
      title: t("interviews"),
      href: "/contribute/interview",
      Icon: UsersRound,
      items: mine.interviews,
    },
  ];
  return (
    <div className="space-y-8">
      <div className="workspace-intro section-intro">
        <PageHeader title={t("contributions")} description={t("contributionsLead")} />
        <ProductFigure panel links={["/contribute", "/salaries"]} />
      </div>
      {groups.map((g) => (
        <section key={g.id} aria-labelledby={g.id} className="space-y-3">
          <h2 id={g.id} className="flex items-center gap-2 text-xl font-bold">
            <g.Icon aria-hidden className="size-5" />
            {g.title}
          </h2>
          <ContributionList add={g.href} items={g.items} locale={locale === "en" ? "en" : "fa"} />
        </section>
      ))}
    </div>
  );
}
