import { ArrowLeft, BadgeCheck, FileChartColumn, Hourglass, MessageSquareReply } from "lucide-react";
import { ProductFigure } from "@/components/product-figure";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { IndustryTile } from "@/components/industry-tile";
import { AppLink } from "@/components/app-link";
import { call, unwrap } from "@/lib/api";
import type { MyPage } from "@/lib/employer";
import { requireSession } from "@/lib/session";

export default async function EmployerHome({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("employer");
  const session = await requireSession();
  if (!session.org) {
    return (
      <div className="space-y-6">
        <PageHeader title={t("title")} description={t("lead")} />
        <Alert tone="warning" role="status" data-testid="no-org">
          {t("noOrg")}
        </Alert>
      </div>
    );
  }
  const mine = await call<{
    items: MyPage[];
    pending_claims: {
      id: string;
      company_id: string;
      company: { name_fa: string; name_en: string | null };
      status: string;
      needs: string | null;
    }[];
  }>("/v1/employer/companies", { auth: true });
  const { items: pages, pending_claims: pending } = unwrap(mine);
  return (
    <div className="space-y-8">
      <div className="workspace-intro section-intro">
        <PageHeader
          title={t("title")}
          description={t("lead")}
          actions={
            <>
              <Button asChild variant="secondary">
                <AppLink href="/employer/benchmarks">
                  <FileChartColumn aria-hidden /> {t("benchmarks")}
                </AppLink>
              </Button>
              <Button asChild>
                <AppLink href="/employer/claim">
                  <BadgeCheck aria-hidden /> {t("claim")}
                </AppLink>
              </Button>
            </>
          }
        />
        <ProductFigure panel links={["/employer/benchmarks", "/salaries"]} />
      </div>
      <section aria-labelledby="mine" className="space-y-3">
        <SectionTitle id="mine" className="text-xl font-bold">
          {t("myPages")}
        </SectionTitle>
        {pages.length ? (
          <ul className="grid gap-3 sm:grid-cols-2">
            {pages.map((c) => (
              <li key={c.id}>
                <AppLink href={`/employer/${c.id}`} className="block">
                  <Card interactive>
                    <CardHeader>
                      <IndustryTile industry={c.industry ?? null} />
                      <CardTitle as="h3" icon={null}>
                        {lang === "fa" ? c.name_fa : (c.name_en ?? c.name_fa)}
                      </CardTitle>
                      <CardDescription>
                        <Badge tone="success">{t(c.role)}</Badge>
                        {c.core_linked ? <Badge className="ms-2">{t("core")}</Badge> : null}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="flex items-center gap-2 text-sm">
                      <MessageSquareReply aria-hidden className="size-4" />
                      {t("reviewQueue")}
                      <ArrowLeft aria-hidden className="ms-auto size-4 ltr:rotate-180" />
                    </CardContent>
                  </Card>
                </AppLink>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            compact
            product="shafaf"
            title={t("noPages")}
            description={t("claimLead")}
            actions={
              <Button asChild>
                <AppLink href="/employer/claim">
                  <BadgeCheck aria-hidden /> {t("claim")}
                </AppLink>
              </Button>
            }
          />
        )}
      </section>
      {pending.length ? (
        <section aria-labelledby="pend" className="space-y-2">
          <SectionTitle id="pend" className="text-xl font-bold">
            {t("claimPending")}
          </SectionTitle>
          <ul className="grid gap-3 text-sm sm:grid-cols-2">
            {pending.map((p) => (
              <li key={p.id} className="flex items-center gap-3 rounded-lg border border-border bg-surface p-4">
                <Hourglass aria-hidden className="size-5 shrink-0" />
                <span className="grid gap-0.5">
                  <strong>{lang === "fa" ? p.company.name_fa : (p.company.name_en ?? p.company.name_fa)}</strong>
                  <span className="text-muted">{t(`claimWaits.${p.needs ?? "moderator"}` as never)}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
