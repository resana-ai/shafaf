import { SectionTitle } from "@resana/ui/section-title";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ClaimActions, MergeForm, SuggestionActions } from "@/components/console/ops-forms";
import { call, unwrap } from "@/lib/api";

interface Suggestion {
  id: string;
  name_fa: string;
  name_en: string | null;
  city: string | null;
  website: string | null;
  waiting_reviews: number;
}
interface Claim {
  id: string;
  company_id: string;
  org_id: string;
  method: string;
  email_domain: string | null;
  status: string;
  needs: string | null;
}

export default async function ConsoleCompanies({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("console");
  const [suggestions, claims, companies] = await Promise.all([
    call<{ items: Suggestion[] }>("/v1/moderation/company-suggestions", { auth: true }),
    call<{ items: Claim[] }>("/v1/moderation/claims", { auth: true }),
    call<{ items: { id: string; slug: string; name_fa: string }[] }>("/v1/companies?limit=100"),
  ]);
  const list = unwrap(companies).items.map((c) => ({ id: c.id, name: c.name_fa }));
  const pendingSuggestions = unwrap(suggestions).items;
  const pendingClaims = unwrap(claims).items;
  return (
    <div className="space-y-10">
      <section aria-labelledby="sg" className="space-y-3">
        <SectionTitle id="sg" className="text-xl font-bold">
          {t("suggestions")}
        </SectionTitle>
        {pendingSuggestions.length ? (
          <Table aria-label={t("suggestions")}>
            <THead>
              <TR>
                <TH scope="col">{t("name")}</TH>
                <TH scope="col">{t("waiting")}</TH>
                <TH scope="col">
                  <span className="sr-only">{t("actions")}</span>
                </TH>
              </TR>
            </THead>
            <TBody>
              {pendingSuggestions.map((s) => (
                <TR key={s.id}>
                  <TD mobileLabel={t("name")}>
                    {s.name_fa}
                    {s.name_en ? ` / ${s.name_en}` : ""}
                    {s.city ? ` · ${s.city}` : ""}
                  </TD>
                  <TD mobileLabel={t("waiting")} className="tabular-nums">
                    {s.waiting_reviews}
                  </TD>
                  <TD mobileLabel={t("actions")}>
                    <SuggestionActions id={s.id} candidates={list} />
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        ) : (
          <p className="text-muted">{t("none")}</p>
        )}
      </section>
      <section aria-labelledby="cl" className="space-y-3">
        <SectionTitle id="cl" className="text-xl font-bold">
          {t("claims")}
        </SectionTitle>
        {pendingClaims.length ? (
          <Table aria-label={t("claims")}>
            <THead>
              <TR>
                <TH scope="col">{t("claim")}</TH>
                <TH scope="col">{t("method")}</TH>
                <TH scope="col">{t("status")}</TH>
                <TH scope="col">
                  <span className="sr-only">{t("actions")}</span>
                </TH>
              </TR>
            </THead>
            <TBody>
              {pendingClaims.map((c) => (
                <TR key={c.id}>
                  <TD mobileLabel={t("claim")}>
                    <span className="num-latin">{c.company_id}</span>
                    <br />
                    <span className="num-latin text-muted">{c.org_id}</span>
                  </TD>
                  <TD mobileLabel={t("method")}>
                    {c.method}
                    {c.email_domain ? ` · ${c.email_domain}` : ""}
                  </TD>
                  <TD mobileLabel={t("status")}>
                    {c.status}
                    {c.needs ? ` · ${c.needs}` : ""}
                  </TD>
                  <TD mobileLabel={t("actions")}>
                    <ClaimActions id={c.id} />
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        ) : (
          <p className="text-muted">{t("none")}</p>
        )}
      </section>
      <section aria-labelledby="mg" className="space-y-3">
        <SectionTitle id="mg" className="text-xl font-bold">
          {t("merge")}
        </SectionTitle>
        <p className="text-sm text-muted">{t("mergeNote")}</p>
        {list.length > 1 ? <MergeForm companies={list} /> : null}
      </section>
    </div>
  );
}
