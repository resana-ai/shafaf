import { ProductFigure } from "@/components/product-figure";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { ArrowLeft, Banknote, MessageSquareText, Users } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { call } from "@/lib/api";
import type { Access } from "@/lib/types";

export default async function ContributeHub({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("contribute");
  const access = (await call<{ level: string; unlock_until: string | null }>("/v1/me/access", { auth: true })).data;
  const items = [
    {
      href: "/contribute/salary",
      icon: <Banknote aria-hidden className="size-6 text-brand" />,
      title: t("salary"),
      body: t("salaryBody"),
    },
    {
      href: "/contribute/review",
      icon: <MessageSquareText aria-hidden className="size-6 text-brand" />,
      title: t("review"),
      body: t("reviewBody"),
    },
    {
      href: "/contribute/interview",
      icon: <Users aria-hidden className="size-6 text-brand" />,
      title: t("interview"),
      body: t("interviewBody"),
    },
  ];
  return (
    <div className="space-y-6">
      <div className="workspace-intro section-intro">
        <PageHeader
          title={t("title")}
          description={t("lead")}
          meta={
            access ? (
              <span className="text-sm text-muted">{access.level === "full" ? t("accessOn") : t("accessOff")}</span>
            ) : null
          }
        />
        <ProductFigure panel links={["/me/contributions", "/salaries"]} />
      </div>
      <ul className="grid gap-4 md:grid-cols-3">
        {items.map((item) => (
          <li key={item.href}>
            <AppLink href={item.href} className="block h-full">
              <Card interactive className="h-full">
                <CardHeader>
                  {item.icon}
                  <CardTitle as="h2" icon={null}>
                    {item.title}
                  </CardTitle>
                  <CardDescription>{item.body}</CardDescription>
                </CardHeader>
                <CardContent className="flex items-center gap-2 text-sm font-medium">
                  {t("start")}
                  <ArrowLeft aria-hidden className="size-4 ltr:rotate-180" />
                </CardContent>
              </Card>
            </AppLink>
          </li>
        ))}
      </ul>
      <Card tone="sunken">
        <CardHeader>
          <CardTitle as="h2">{t("whyAnon")}</CardTitle>
          <CardDescription>{t("whyAnonBody")}</CardDescription>
        </CardHeader>
      </Card>
    </div>
  );
}
export type { Access };
