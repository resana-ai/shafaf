import GuideArt from "@/components/guide-art";
import { ProductGuide } from "@/components/product-guide";
import { SignInNotice } from "@/components/sign-in-notice";
import { ProductFigure } from "@/components/product-figure";
import { RoleCompanySearch } from "@/components/role-company-search";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { SectionTitle } from "@resana/ui/section-title";
import { BadgeX, BriefcaseBusiness, Calculator, PenLine, Scale, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { IndustryTile } from "@/components/industry-tile";
import { AppLink } from "@/components/app-link";
import { getPathname } from "@/i18n/navigation";
import { JsonLd } from "@/components/json-ld";
import { call } from "@/lib/api";
import { TAGS } from "@/lib/data";
import { salaryPath } from "@/lib/format";
import type { Company, Page, Role } from "@/lib/types";

export const revalidate = 300;

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("meta");
  return { title: { absolute: t("title") }, description: t("description"), alternates: { canonical: "/" } };
}

export default async function Home({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("home");
  const lang = (await getLocale()) as "fa" | "en";
  const searchPath = getPathname({ locale: lang, href: "/search" });
  const [roles, companies] = await Promise.all([
    call<{ items: Role[] }>("/v1/roles?limit=12", { tags: [TAGS.salaries] }),
    call<Page<Company>>("/v1/companies?limit=6", { tags: [TAGS.companies] }),
  ]);
  const popular = (roles.data?.items ?? []).filter((r) => r.has_data).slice(0, 12);
  const firms = companies.data?.items ?? [];
  return (
    <div className="space-y-12">
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@type": "WebSite",
          name: "شفاف",
          alternateName: "Shafaf",
          inLanguage: ["fa", "en"],
          potentialAction: {
            "@type": "SearchAction",
            target: `${searchPath}?q={query}`,
            "query-input": "required name=query",
          },
        }}
      />
      <SignInNotice fa={locale === "fa"} />
      <section className="product-hero">
        <div className="product-copy">
          <h1 className="text-4xl font-extrabold tracking-tight sm:text-5xl">{t("title")}</h1>
          <p className="max-w-2xl text-lg text-muted">{t("lead")}</p>
          <RoleCompanySearch />
        </div>
        <ProductFigure />
      </section>
      <ProductGuide fa={locale === "fa"} />

      <section aria-labelledby="popular" className="space-y-4">
        <SectionTitle id="popular" className="text-xl font-bold">
          {t("popularRoles")}
        </SectionTitle>
        {popular.length ? (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {popular.map((role) => (
              <li key={role.id}>
                <AppLink
                  href={salaryPath(role.slug)}
                  className="flex items-center gap-3 rounded-lg border border-border bg-surface p-4 transition hover:border-brand"
                >
                  <BriefcaseBusiness aria-hidden className="size-5 shrink-0" />
                  <span className="font-semibold">{lang === "fa" ? role.title_fa : role.title_en}</span>
                </AppLink>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted">{t("empty")}</p>
        )}
      </section>

      <section aria-labelledby="give" className="grid gap-4 sm:grid-cols-2">
        <Card tone="flow">
          <CardHeader>
            <CardTitle as="h2" id="give">
              {t("give")}
            </CardTitle>
            <CardDescription>{t("giveBody")}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild>
              <AppLink href="/contribute/salary">
                <PenLine aria-hidden /> {(await getTranslations("nav"))("contribute")}
              </AppLink>
            </Button>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle as="h2" className="flex items-center gap-2">
              {t("calculator")}
            </CardTitle>
            <CardDescription>{t("calculatorBody")}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild variant="secondary">
              <AppLink href="/calculator">
                <Calculator aria-hidden /> {(await getTranslations("nav"))("calculator")}
              </AppLink>
            </Button>
          </CardContent>
        </Card>
      </section>

      {firms.length ? (
        <section aria-labelledby="firms" className="space-y-4">
          <div className="flex items-baseline justify-between">
            <SectionTitle id="firms" className="text-xl font-bold">
              {t("companies")}
            </SectionTitle>
            <AppLink href="/companies" className="text-sm underline">
              {(await getTranslations("company"))("list")}
            </AppLink>
          </div>
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {firms.map((c) => (
              <li key={c.id}>
                <AppLink
                  href={`/companies/${c.slug}`}
                  className="flex items-center justify-between gap-3 rounded-lg border border-border bg-surface p-4 transition hover:border-brand"
                >
                  <IndustryTile industry={c.industry ?? null} />
                  <span className="grow font-semibold">{lang === "fa" ? c.name_fa : (c.name_en ?? c.name_fa)}</span>
                  {typeof c.ratings?.overall === "number" ? (
                    <span className="tabular-nums text-sm text-muted">
                      ★ {c.ratings.overall.toLocaleString(lang === "fa" ? "fa-IR" : "en", { maximumFractionDigits: 1 })}
                    </span>
                  ) : null}
                </AppLink>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section aria-label={t("trust1")} className="grid gap-6 sm:grid-cols-3">
        {[
          {
            icon: <ShieldCheck aria-hidden className="size-6 text-brand" />,
            title: t("trust1"),
            body: t("trust1Body"),
          },
          { icon: <Scale aria-hidden className="size-6 text-brand" />, title: t("trust2"), body: t("trust2Body") },
          {
            icon: <BadgeX aria-hidden className="size-6 text-brand" />,
            title: t("trust3"),
            body: t("trust3Body"),
          },
        ].map((item) => (
          <div key={item.title} className="space-y-2">
            {item.icon}
            <h3 className="font-semibold">{item.title}</h3>
            <p className="text-sm text-muted">{item.body}</p>
          </div>
        ))}
      </section>
      <GuideArt locale={locale === "fa" ? "fa" : "en"} />
    </div>
  );
}
