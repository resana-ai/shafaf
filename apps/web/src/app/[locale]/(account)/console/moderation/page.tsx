import { Badge } from "@resana/ui/badge";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { call, unwrap } from "@/lib/api";
import { digits } from "@/lib/format";

interface Case {
  id: string;
  queue: string;
  target_type: string;
  risk_level: string;
  status: string;
  age_hours: number;
  ai_unavailable: boolean;
  awaiting_second: boolean;
  categories: string[];
}

export default async function ModerationQueue({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("console");
  const raw = (await searchParams).queue;
  const queue = Array.isArray(raw) ? raw[0] : raw;
  const r = await call<{ items: Case[]; open_total: number }>(
    `/v1/moderation/cases?status=open,claimed${queue ? `&queue=${encodeURIComponent(queue)}` : ""}`,
    { auth: true },
  );
  if (r.status === 403) return <p role="alert">{t("noAccess")}</p>;
  const { items, open_total: openTotal } = unwrap(r);
  const anyAiDown = items.some((c) => c.ai_unavailable);
  return (
    <div className="space-y-4">
      {anyAiDown ? (
        <p role="status" className="rounded-md bg-warning-soft p-3 text-sm text-warning-fg">
          {t("aiDown")}
        </p>
      ) : null}
      <p className="text-sm text-muted">
        {t("open")}: <strong className="tabular-nums">{digits(openTotal, lang)}</strong>
      </p>
      {items.length ? (
        <Table aria-label={t("cases")}>
          <THead>
            <TR>
              <TH scope="col">{t("case")}</TH>
              <TH scope="col">{t("queue")}</TH>
              <TH scope="col">{t("risk")}</TH>
              <TH scope="col">{t("age")}</TH>
              <TH scope="col">{t("categories")}</TH>
            </TR>
          </THead>
          <TBody>
            {items.map((c) => (
              <TR key={c.id}>
                <TD mobileLabel={t("case")}>
                  <AppLink href={`/console/moderation/${c.id}`} className="underline num-latin">
                    {c.id}
                  </AppLink>{" "}
                  <span className="text-muted">{c.target_type}</span>
                </TD>
                <TD mobileLabel={t("queue")}>
                  {c.queue}
                  {c.awaiting_second ? (
                    <Badge tone="warning" className="ms-2">
                      {t("awaitingSecond")}
                    </Badge>
                  ) : null}
                </TD>
                <TD mobileLabel={t("risk")}>
                  <Badge tone={c.risk_level === "high" ? "danger" : c.risk_level === "medium" ? "warning" : "neutral"}>
                    {c.risk_level}
                  </Badge>
                </TD>
                <TD mobileLabel={t("age")} className="tabular-nums">
                  {digits(c.age_hours, lang)}
                </TD>
                <TD mobileLabel={t("categories")} className="text-sm">
                  {c.categories.join("، ") || "—"}
                </TD>
              </TR>
            ))}
          </TBody>
        </Table>
      ) : (
        <p className="text-muted">{t("noCases")}</p>
      )}
    </div>
  );
}
