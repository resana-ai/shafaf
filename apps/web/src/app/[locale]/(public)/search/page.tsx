import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { RoleCompanySearch } from "@/components/role-company-search";
import { call, unwrap } from "@/lib/api";
import { salaryPath } from "@/lib/format";
import type { Company, Page, Role } from "@/lib/types";

type S = Promise<Record<string, string | string[] | undefined>>;

export const metadata: Metadata = { robots: { index: false, follow: true } };

export default async function SearchPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: S;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("search");
  const raw = (await searchParams).q;
  const q = (Array.isArray(raw) ? raw[0] : raw)?.trim().slice(0, 80) ?? "";
  const [roles, companies] =
    q.length >= 2
      ? await Promise.all([
          call<{ items: Role[] }>(`/v1/roles?q=${encodeURIComponent(q)}`, { revalidate: 120 }),
          call<Page<Company>>(`/v1/companies?q=${encodeURIComponent(q)}&limit=12`, { revalidate: 120 }),
        ])
      : [null, null];
  const roleItems = roles ? unwrap(roles).items : [];
  const firmItems = companies ? unwrap(companies).items : [];
  return (
    <div className="space-y-8">
      <PageHeader title={q ? `${t("title")}: ${q}` : t("title")} description={t("hint")} />
      <div className="md:hidden">
        <RoleCompanySearch key={q} query={q} />
      </div>
      {q.length >= 2 && roleItems.length === 0 && firmItems.length === 0 ? (
        <div className="space-y-2" role="status">
          <p>{t("none")}</p>
          <p className="flex gap-4 text-sm">
            <AppLink href={`/contribute/salary?suggest_role=${encodeURIComponent(q)}`} className="underline">
              {t("suggestRole")}
            </AppLink>
            <AppLink href={`/companies?q=${encodeURIComponent(q)}`} className="underline">
              {t("suggestCompany")}
            </AppLink>
          </p>
        </div>
      ) : null}
      {roleItems.length ? (
        <section aria-labelledby="sr" className="space-y-2">
          <SectionTitle id="sr" className="text-lg font-bold">
            {t("roles")}
          </SectionTitle>
          <ul className="grid gap-2 sm:grid-cols-2">
            {roleItems.map((r) => (
              <li key={r.id}>
                <AppLink
                  href={salaryPath(r.slug)}
                  className="block rounded-md border border-border bg-surface px-3 py-2 hover:border-brand"
                >
                  {locale === "fa" ? r.title_fa : r.title_en}
                </AppLink>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {firmItems.length ? (
        <section aria-labelledby="sc" className="space-y-2">
          <SectionTitle id="sc" className="text-lg font-bold">
            {t("companies")}
          </SectionTitle>
          <ul className="grid gap-2 sm:grid-cols-2">
            {firmItems.map((c) => (
              <li key={c.id}>
                <AppLink
                  href={`/companies/${c.slug}`}
                  className="block rounded-md border border-border bg-surface px-3 py-2 hover:border-brand"
                >
                  {locale === "fa" ? c.name_fa : (c.name_en ?? c.name_fa)}
                </AppLink>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
