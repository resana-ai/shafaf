"use client";

import { Check, Gavel, LogIn, Merge } from "lucide-react";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff } from "@/lib/client";

function useAction() {
  const router = useRouter();
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  return {
    problem,
    busy,
    async run(path: string, body: unknown, method = "POST") {
      setBusy(true);
      setProblem(null);
      const r = await bff(path, { method, body });
      setBusy(false);
      if (r.ok) router.refresh();
      else setProblem(r.problem);
      return r.ok;
    },
  };
}

/** Acknowledge a legal takedown request, hide it for now (obvious cases only) or decide it; a second moderator decides, never the first. */
export function TakedownActions({ id, state }: { id: string; state: string }) {
  const t = useTranslations("console");
  const { problem, busy, run } = useAction();
  const [decision, setDecision] = useState("keep");
  const [text, setText] = useState("");
  return (
    <div className="space-y-3">
      <ProblemAlert problem={problem} />
      {state === "received" ? (
        <div className="flex gap-2">
          <Button
            size="sm"
            variant="secondary"
            loading={busy}
            onClick={() =>
              void run(`moderation/takedowns/${id}/decisions`, { action: "acknowledge", interim_hide: false })
            }
          >
            {t("acknowledge")}
          </Button>
          <Button
            size="sm"
            variant="secondary"
            loading={busy}
            onClick={() =>
              void run(`moderation/takedowns/${id}/decisions`, { action: "acknowledge", interim_hide: true })
            }
          >
            {t("acknowledgeHide")}
          </Button>
        </div>
      ) : null}
      {["under_review", "author_notified", "interim_hidden", "acknowledged"].includes(state) ? (
        <form
          className="space-y-2"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void run(`moderation/takedowns/${id}/decisions`, {
              action: "decide",
              decision,
              reason_code: "takedown",
              text,
            });
          }}
        >
          <Field label={t("decision")}>
            <NativeSelect value={decision} onChange={(e) => setDecision(e.target.value)}>
              {["keep", "edit_requested", "partial_mask", "remove"].map((d) => (
                <option key={d} value={d}>
                  {t(`takedownDecisions.${d}`)}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label={t("writtenReason")}>
            <Textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} />
          </Field>
          <Button type="submit" size="sm" loading={busy} disabled={text.trim().length < 10}>
            <Gavel aria-hidden /> {t("decide")}
          </Button>
        </form>
      ) : null}
    </div>
  );
}

export function SuggestionActions({ id, candidates }: { id: string; candidates: { id: string; name: string }[] }) {
  const t = useTranslations("console");
  const { problem, busy, run } = useAction();
  const [target, setTarget] = useState(candidates[0]?.id ?? "");
  return (
    <div className="space-y-2">
      <ProblemAlert problem={problem} />
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          loading={busy}
          onClick={() => void run(`moderation/company-suggestions/${id}/decisions`, { decision: "approve" })}
        >
          <Check aria-hidden /> {t("approve")}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          loading={busy}
          onClick={() => void run(`moderation/company-suggestions/${id}/decisions`, { decision: "reject" })}
        >
          {t("reject")}
        </Button>
        {candidates.length ? (
          <span className="flex items-center gap-2">
            <NativeSelect aria-label={t("mergeInto")} value={target} onChange={(e) => setTarget(e.target.value)}>
              {candidates.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </NativeSelect>
            <Button
              size="sm"
              variant="secondary"
              loading={busy}
              onClick={() =>
                void run(`moderation/company-suggestions/${id}/decisions`, { decision: "merge", merge_into: target })
              }
            >
              {t("mergeInto")}
            </Button>
          </span>
        ) : null}
      </div>
    </div>
  );
}

export function ClaimActions({ id }: { id: string }) {
  const t = useTranslations("console");
  const { problem, busy, run } = useAction();
  return (
    <div className="space-y-2">
      <ProblemAlert problem={problem} />
      <div className="flex gap-2">
        {(["approve", "reject", "needs_evidence"] as const).map((d) => (
          <Button
            key={d}
            size="sm"
            variant={d === "approve" ? "primary" : "secondary"}
            loading={busy}
            onClick={() => void run(`moderation/claims/${id}/decisions`, { decision: d })}
          >
            {t(`claimDecisions.${d}`)}
          </Button>
        ))}
      </div>
    </div>
  );
}

export function MergeForm({ companies }: { companies: { id: string; name: string }[] }) {
  const t = useTranslations("console");
  const { problem, busy, run } = useAction();
  const [source, setSource] = useState(companies[0]?.id ?? "");
  const [target, setTarget] = useState(companies[1]?.id ?? "");
  return (
    <form
      className="grid max-w-xl gap-3 sm:grid-cols-2"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        void run("moderation/companies/merge", { source_id: source, target_id: target });
      }}
    >
      <div className="sm:col-span-2">
        <ProblemAlert problem={problem} />
      </div>
      <Field label={t("mergeSource")}>
        <NativeSelect value={source} onChange={(e) => setSource(e.target.value)}>
          {companies.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("mergeTarget")}>
        <NativeSelect value={target} onChange={(e) => setTarget(e.target.value)}>
          {companies.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Button type="submit" variant="secondary" loading={busy} disabled={!source || source === target}>
        <Merge aria-hidden /> {t("merge")}
      </Button>
    </form>
  );
}

export function PriceIndexForm({
  rows,
}: {
  rows: { month: string; value: number; source: string; status: string; entered_by_me: boolean }[];
}) {
  const t = useTranslations("console");
  const { problem, busy, run } = useAction();
  const [month, setMonth] = useState("");
  const [value, setValue] = useState("");
  const [source, setSource] = useState("");
  return (
    <div className="space-y-4">
      <ProblemAlert problem={problem} />
      <form
        className="grid max-w-2xl gap-3 sm:grid-cols-4"
        noValidate
        onSubmit={async (e) => {
          e.preventDefault();
          if (await run("ops/price-index", { month, value: Number(value), source })) {
            setMonth("");
            setValue("");
          }
        }}
      >
        <Field label={t("month")} hint="1405-09">
          <Input dir="ltr" value={month} onChange={(e) => setMonth(e.target.value)} />
        </Field>
        <Field label={t("value")}>
          <Input dir="ltr" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />
        </Field>
        <Field label={t("source")}>
          <Input value={source} onChange={(e) => setSource(e.target.value)} />
        </Field>
        <div className="flex items-end">
          <Button type="submit" loading={busy}>
            <LogIn aria-hidden /> {t("enter")}
          </Button>
        </div>
      </form>
      <ul className="space-y-1 text-sm">
        {rows.map((r) => (
          <li key={r.month} className="flex flex-wrap items-center gap-3 border-b border-border/60 py-1">
            <span className="num-latin w-20">{r.month}</span>
            <span className="num-latin w-24 tabular-nums">{r.value}</span>
            <span className="flex-1 text-muted">{r.source}</span>
            <Badge tone={r.status === "approved" ? "success" : "warning"}>
              {t(`indexStatus.${r.status}` as never)}
            </Badge>
            {r.status !== "approved" ? (
              <Button
                size="sm"
                variant="secondary"
                disabled={r.entered_by_me || busy}
                title={r.entered_by_me ? t("secondPerson") : undefined}
                onClick={() => void run(`ops/price-index/${r.month}/approve`, {})}
              >
                <Check aria-hidden /> {t("approve")}
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function RollbackForm({
  versions,
}: {
  versions: { version: string; status: string; cell_count: number; published_at: string; reason: string }[];
}) {
  const t = useTranslations("console");
  const { problem, busy, run } = useAction();
  const [reason, setReason] = useState("");
  return (
    <div className="space-y-3">
      <ProblemAlert problem={problem} />
      <Field label={t("rollbackReason")}>
        <Input value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
      <ul className="space-y-1 text-sm">
        {versions.map((v) => (
          <li key={v.version} className="flex flex-wrap items-center gap-3 border-b border-border/60 py-1">
            <span className="num-latin">{v.version}</span>
            <Badge tone={v.status === "active" ? "success" : "neutral"}>{v.status}</Badge>
            <span className="text-muted">
              {v.reason} · {v.cell_count}
            </span>
            {v.status === "active" ? (
              <Button
                size="sm"
                variant="secondary"
                loading={busy}
                disabled={reason.trim().length < 5}
                onClick={() => void run(`ops/aggregates/${v.version}/rollback`, { reason })}
              >
                {t("rollback")}
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
