"use client";

import { Button } from "@resana/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { NativeSelect } from "@resana/ui/select";
import { Textarea } from "@resana/ui/input";
import { Flag, Send, ThumbsUp, Undo2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, useSyncExternalStore } from "react";
import { ProblemAlert } from "@/components/forms/ui";
import { currentLoginUrl, SignInHere } from "@/components/sign-in-here";
import { type ApiProblem, bff } from "@/lib/client";

const subscribe = () => () => undefined;
const signedIn = () => document.cookie.split("; ").some((part) => part === "shafaf_in=1");

const REASONS = [
  "personal_data",
  "harassment",
  "criminal_allegation",
  "spam",
  "conflict_of_interest",
  "fake",
  "other",
] as const;

/** Replies can be reported, but only reviews and interview experiences accept votes. */
export function ReviewActions({ kind, id }: { kind: "review" | "interview" | "response"; id: string }) {
  const t = useTranslations("company");
  const tr = useTranslations("report");
  const isIn = useSyncExternalStore(subscribe, signedIn, () => false);
  const [voted, setVoted] = useState(false);
  const [voting, setVoting] = useState(false);
  const [voteError, setVoteError] = useState<ApiProblem | null>(null);
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<string>("personal_data");
  const [note, setNote] = useState("");
  const [state, setState] = useState<"idle" | "sent">("idle");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);

  async function vote() {
    if (voting || kind === "response" || (voted && kind === "interview")) return;
    if (!isIn) return window.location.assign(currentLoginUrl());
    setVoting(true);
    setVoteError(null);
    const r = await bff(`${kind === "review" ? "reviews" : "interviews"}/${encodeURIComponent(id)}/vote`, {
      method: voted ? "DELETE" : "PUT",
    });
    setVoting(false);
    if (r.ok) setVoted(!voted);
    else setVoteError(r.problem);
  }

  async function report() {
    setBusy(true);
    setProblem(null);
    const r = await bff("content-reports", { body: { target_type: kind, target_id: id, reason, note: note || null } });
    setBusy(false);
    if (r.ok) setState("sent");
    else setProblem(r.problem);
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      {kind !== "response" ? (
        <Button
          type="button"
          size="sm"
          variant="ghost"
          loading={voting}
          disabled={voted && kind === "interview"}
          onClick={() => void vote()}
          aria-pressed={voted}
          data-testid="vote"
        >
          {voted && kind === "review" ? (
            <Undo2 aria-hidden className="size-4" />
          ) : (
            <ThumbsUp aria-hidden className="size-4" />
          )}
          {voted ? t(kind === "review" ? "undoVote" : "voted") : t("helpfulAction")}
        </Button>
      ) : null}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogTrigger asChild>
          <Button type="button" size="sm" variant="ghost">
            <Flag aria-hidden className="size-4" />
            {tr(kind === "response" ? "responseAction" : "action")}
          </Button>
        </DialogTrigger>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{tr("title")}</DialogTitle>
            <DialogDescription>{tr("lead")}</DialogDescription>
          </DialogHeader>
          {!isIn ? (
            <SignInHere className="underline" returnTo="/">
              {tr("signin")}
            </SignInHere>
          ) : state === "sent" ? (
            <p role="status">{tr("sent")}</p>
          ) : (
            <div className="space-y-4">
              <ProblemAlert problem={problem} />
              <Field label={tr("reason")}>
                <NativeSelect disabled={busy} value={reason} onChange={(event) => setReason(event.target.value)}>
                  {REASONS.map((value) => (
                    <option key={value} value={value}>
                      {tr(`reasons.${value}`)}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
              <Field label={tr("note")} optional>
                <Textarea
                  disabled={busy}
                  value={note}
                  maxLength={1000}
                  onChange={(event) => setNote(event.target.value)}
                  rows={3}
                />
              </Field>
            </div>
          )}
          <DialogFooter>
            {isIn && state === "idle" ? (
              <Button type="button" loading={busy} onClick={() => void report()}>
                <Send aria-hidden /> {tr("send")}
              </Button>
            ) : null}
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {voteError ? <ProblemAlert problem={voteError} /> : null}
    </div>
  );
}
