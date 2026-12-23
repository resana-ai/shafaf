"use client";

import { BadgeCheck, Gavel } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff } from "@/lib/client";

const DECISIONS = ["publish", "publish_masked", "needs_changes", "reject", "remove", "restore", "keep"] as const;
const REASONS = [
  "ok",
  "pii_masked",
  "needs_edit",
  "spam",
  "duplicate",
  "personal_data",
  "criminal_allegation",
  "harassment",
  "conflict_of_interest",
  "policy",
];

/** One decision on one case: claim it, then decide with a policy code. A removal after publication waits for a second moderator. */
export function CaseDecision({
  id,
  status,
  claimedByMe,
  queue,
  reviewAccess,
  awaitingSecond = false,
}: {
  id: string;
  status: string;
  claimedByMe: boolean;
  queue: string;
  reviewAccess?: "ready" | "needs_other" | "claimed_elsewhere";
  awaitingSecond?: boolean;
}) {
  const t = useTranslations("console");
  const router = useRouter();
  const [decision, setDecision] = useState<string>(awaitingSecond ? "" : queue === "appeal" ? "restore" : "publish");
  const [reason, setReason] = useState("ok");
  const [note, setNote] = useState("");
  const [mask, setMask] = useState("");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [receipt, setReceipt] = useState<"waiting" | "decided" | null>(null);
  const [busy, setBusy] = useState(false);

  async function claim() {
    setBusy(true);
    setProblem(null);
    const r = await bff(`moderation/cases/${id}/claim`, { method: "POST", body: {} });
    setBusy(false);
    if (r.ok) router.refresh();
    else setProblem(r.problem);
  }
  async function decide() {
    if (busy || !decision) return;
    setBusy(true);
    setProblem(null);
    const kinds =
      decision === "publish_masked"
        ? mask
            .split(",")
            .map((m) => m.trim())
            .filter(Boolean)
        : [];
    const r = await bff<{ status?: string; awaiting_second?: boolean }>(`moderation/cases/${id}/decisions`, {
      body: { decision, reason_code: reason, note: note || null, mask_kinds: kinds.length ? kinds : null },
    });
    setBusy(false);
    if (r.ok) {
      if (r.data?.status === "awaiting_second_moderator" || r.data?.awaiting_second) setReceipt("waiting");
      else if (r.data?.status === "decided") setReceipt("decided");
      router.refresh();
    } else setProblem(r.problem);
  }
  if (status === "decided" || receipt === "decided")
    return (
      <Alert tone="success" role="status">
        {t("decided")}
      </Alert>
    );
  if (receipt === "waiting" || reviewAccess === "needs_other")
    return (
      <Alert tone="info" role="status">
        {t(receipt || awaitingSecond ? "awaitingSecond" : "independentReview")}
      </Alert>
    );
  if (reviewAccess === "claimed_elsewhere" || (status === "claimed" && !claimedByMe && !reviewAccess))
    return (
      <Alert tone="info" role="status">
        {t("claimedElsewhere")}
      </Alert>
    );
  return (
    <form
      className="max-w-lg space-y-4"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        void decide();
      }}
    >
      <ProblemAlert problem={problem} />
      {!claimedByMe && (status === "open" || reviewAccess === "ready") ? (
        <Button type="button" variant="secondary" loading={busy} onClick={() => void claim()} data-testid="claim-case">
          <BadgeCheck aria-hidden /> {t("claim")}
        </Button>
      ) : null}
      <fieldset disabled={busy} className="min-w-0 space-y-4">
        <Field label={t("decision")}>
          <NativeSelect
            value={decision}
            onChange={(e) => {
              setDecision(e.target.value);
              setMask("");
            }}
            data-testid="decision"
          >
            {awaitingSecond ? (
              <option value="" disabled>
                {t("chooseDecision")}
              </option>
            ) : null}
            {DECISIONS.map((d) => (
              <option key={d} value={d}>
                {t(`decisions.${d}`)}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label={t("reasonCode")}>
          <NativeSelect value={reason} onChange={(e) => setReason(e.target.value)}>
            {REASONS.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </NativeSelect>
        </Field>
        {decision === "publish_masked" ? (
          <Field label={t("maskKinds")} hint="mobile, email, name">
            <Input dir="ltr" value={mask} onChange={(e) => setMask(e.target.value)} />
          </Field>
        ) : null}
        <Field label={t("note")} optional>
          <Textarea rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <Button type="submit" disabled={!decision} loading={busy} data-testid="decide">
          <Gavel aria-hidden /> {t("decide")}
        </Button>
      </fieldset>
    </form>
  );
}
