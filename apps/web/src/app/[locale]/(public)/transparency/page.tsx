import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { call } from "@/lib/api";
import { digits } from "@/lib/format";

export const revalidate = 3600;

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("transparency");
  return { title: t("title"), alternates: { canonical: "/transparency" } };
}

interface Report {
  received: { reviews: number; interviews: number };
  review_status: Record<string, number>;
  decisions: { decision: string; reason: string | null; count: number }[];
  takedown_requests: { requester_type: string; decision: string | null; count: number }[];
}

export default async function TransparencyPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("transparency");
  const tm = await getTranslations("me");
  const tl = await getTranslations("legal");
  const r = (await call<Report>("/v1/transparency")).data;
  const n = (value: number) => digits(value.toLocaleString(lang === "fa" ? "fa-IR" : "en"), lang);
  return (
    <div className="space-y-8">
      <PageHeader title={t("title")} description={t("lead")} />
      {r ? (
        <>
          <section aria-labelledby="rc" className="space-y-2">
            <SectionTitle id="rc" className="text-xl font-bold">
              {t("received")}
            </SectionTitle>
            <dl className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-lg border border-border bg-surface p-4">
                <dt className="text-sm text-muted">{tm("reviews")}</dt>
                <dd className="text-2xl font-bold tabular-nums">{n(r.received.reviews)}</dd>
              </div>
              <div className="rounded-lg border border-border bg-surface p-4">
                <dt className="text-sm text-muted">{tm("interviews")}</dt>
                <dd className="text-2xl font-bold tabular-nums">{n(r.received.interviews)}</dd>
              </div>
            </dl>
          </section>
          <section aria-labelledby="st" className="space-y-2">
            <SectionTitle id="st" className="text-xl font-bold">
              {t("status")}
            </SectionTitle>
            <Table aria-label={t("status")}>
              <THead>
                <TR>
                  <TH scope="col">{t("statusCol")}</TH>
                  <TH scope="col">{t("count")}</TH>
                </TR>
              </THead>
              <TBody>
                {Object.entries(r.review_status).map(([k, v]) => (
                  <TR key={k}>
                    <TD>{tm(`statusValue.${k}` as never)}</TD>
                    <TD className="tabular-nums">{n(v)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </section>
          <section aria-labelledby="dc" className="space-y-2">
            <SectionTitle id="dc" className="text-xl font-bold">
              {t("decisions")}
            </SectionTitle>
            {r.decisions.length ? (
              <Table aria-label={t("decisions")}>
                <THead>
                  <TR>
                    <TH scope="col">{t("decision")}</TH>
                    <TH scope="col">{t("reason")}</TH>
                    <TH scope="col">{t("count")}</TH>
                  </TR>
                </THead>
                <TBody>
                  {r.decisions.map((d) => (
                    <TR key={`${d.decision}-${d.reason}`}>
                      <TD mobileLabel={t("decision")}>{d.decision}</TD>
                      <TD mobileLabel={t("reason")}>{d.reason ?? "—"}</TD>
                      <TD mobileLabel={t("count")} className="tabular-nums">
                        {n(d.count)}
                      </TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            ) : (
              <p className="text-sm text-muted">{t("noDecisions")}</p>
            )}
          </section>
          <section aria-labelledby="tk" className="space-y-2">
            <SectionTitle id="tk" className="text-xl font-bold">
              {t("takedowns")}
            </SectionTitle>
            {r.takedown_requests.length ? (
              <Table aria-label={t("takedowns")}>
                <THead>
                  <TR>
                    <TH scope="col">{tl("requester")}</TH>
                    <TH scope="col">{t("decision")}</TH>
                    <TH scope="col">{t("count")}</TH>
                  </TR>
                </THead>
                <TBody>
                  {r.takedown_requests.map((d) => (
                    <TR key={`${d.requester_type}-${d.decision}`}>
                      <TD mobileLabel={tl("requester")}>{tl(d.requester_type as never)}</TD>
                      <TD mobileLabel={t("decision")}>{d.decision ?? t("pending")}</TD>
                      <TD mobileLabel={t("count")} className="tabular-nums">
                        {n(d.count)}
                      </TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            ) : (
              <p className="text-sm text-muted">{t("noDecisions")}</p>
            )}
          </section>
        </>
      ) : (
        <p>{t("unavailable")}</p>
      )}
    </div>
  );
}
