import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { SectionTitle } from "@resana/ui/section-title";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CaseDecision } from "@/components/console/case-decision";
import { Highlighted } from "@/components/console/highlighted";
import { call, unwrap } from "@/lib/api";
import { getSession } from "@/lib/session";

interface Span {
  start: number;
  end: number;
  kind: string;
  severity: string;
}
interface Detail {
  review_access?: "ready" | "needs_other" | "claimed_elsewhere";
  id: string;
  queue: string;
  target_type: string;
  risk_level: string;
  status: string;
  claimed_by: string | null;
  categories: string[];
  ai_unavailable: boolean;
  awaiting_second: boolean;
  status_of_target?: string;
  texts?: Record<string, { text: string; spans: Span[] } | { text: string; spans: Span[] }[]>;
  ratings?: Record<string, number>;
  signals?: Record<string, unknown>;
}

export default async function CasePage({ params }: { params: Promise<{ locale: string; case: string }> }) {
  const { locale, case: id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("console");
  const session = await getSession();
  const c = unwrap(await call<Detail>(`/v1/moderation/cases/${encodeURIComponent(id)}`, { auth: true }));
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_24rem]">
      <section aria-labelledby="txt" className="space-y-4">
        <SectionTitle id="txt" className="text-xl font-bold">
          {t("highlights")}
        </SectionTitle>
        <p className="flex flex-wrap gap-2">
          <Badge>{c.queue}</Badge>
          <Badge tone={c.risk_level === "high" ? "danger" : "warning"}>
            {t("risk")}: {c.risk_level}
          </Badge>
          {c.categories.map((x) => (
            <Badge key={x} tone="outline">
              {x}
            </Badge>
          ))}
          {c.awaiting_second ? <Badge tone="warning">{t("awaitingSecond")}</Badge> : null}
        </p>
        {Object.entries(c.texts ?? {}).map(([field, value]) => (
          <Card key={field}>
            <CardHeader>
              <CardTitle as="h3">{field}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {Array.isArray(value) ? (
                value.map((v, i) => <Highlighted key={i} text={v.text} spans={v.spans} />)
              ) : (
                <Highlighted text={value.text} spans={value.spans} />
              )}
            </CardContent>
          </Card>
        ))}
        <p className="text-xs text-muted">{t("noAuthor")}</p>
      </section>
      <aside aria-labelledby="dec" className="space-y-3">
        <SectionTitle id="dec" className="text-xl font-bold">
          {t("decision")}
        </SectionTitle>
        <CaseDecision
          key={`${c.id}-${c.awaiting_second}`}
          id={c.id}
          status={c.status}
          claimedByMe={c.claimed_by === session?.id}
          queue={c.queue}
          reviewAccess={c.review_access}
          awaitingSecond={c.awaiting_second}
        />
      </aside>
    </div>
  );
}
