import { Badge } from "@resana/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { TakedownActions } from "@/components/console/ops-forms";
import { call, unwrap } from "@/lib/api";
import { day } from "@/lib/format";

interface Takedown {
  id: string;
  target_type: string;
  target_id: string;
  state: string;
  requester_type: string;
  decision: string | null;
  decision_due: string | null;
  author_deadline: string | null;
  interim_action: string | null;
  history: { at: string; event: string }[];
}

export default async function TakedownQueue({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("console");
  const items = unwrap(await call<{ items: Takedown[] }>("/v1/moderation/takedowns", { auth: true })).items;
  if (!items.length) return <p className="text-muted">{t("noTakedowns")}</p>;
  return (
    <ul className="space-y-4">
      {items.map((d) => (
        <li key={d.id}>
          <Card>
            <CardHeader>
              <CardTitle as="h3" className="flex flex-wrap items-center gap-2">
                <span className="num-latin">{d.id}</span>
                <Badge>{d.state}</Badge>
                <Badge tone="outline">{d.requester_type}</Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p>
                {t("target")}:{" "}
                <span className="num-latin">
                  {d.target_type} {d.target_id}
                </span>
              </p>
              {d.decision_due ? (
                <p>
                  {t("due")}: {day(d.decision_due, lang)}
                </p>
              ) : null}
              {d.interim_action ? (
                <p>
                  {t("interim")}: {d.interim_action}
                </p>
              ) : null}
              <TakedownActions id={d.id} state={d.state} />
            </CardContent>
          </Card>
        </li>
      ))}
    </ul>
  );
}
