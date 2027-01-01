"use client";

import { Pencil, Plus, Scale, Send, Trash2 } from "lucide-react";
import { Badge, type BadgeTone } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import {
  ConfirmDialog,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Link } from "@/i18n/navigation";
import { ProblemAlert } from "@/components/forms/ui";
import { EditInterview, EditReview, EditSalary } from "@/components/me/edit-dialogs";
import { type ApiProblem, bff } from "@/lib/client";
import { day, money, monthLabel } from "@/lib/format";
import type { OwnItem } from "@/lib/types";

const TONE: Record<string, BadgeTone> = {
  accepted: "success",
  published: "success",
  scheduled: "info",
  received: "neutral",
  validating: "info",
  pending_moderation: "info",
  needs_review: "warning",
  needs_changes: "warning",
  hidden_interim: "warning",
  rejected: "danger",
  removed: "danger",
  withdrawn: "neutral",
};

/** The author's own contributions: status in words, a general reason, edit and delete while allowed, and one appeal per decision. */
export function ContributionList({ add, items, locale }: { add: string; items: OwnItem[]; locale: "fa" | "en" }) {
  const t = useTranslations("me");
  const tc = useTranslations("common");
  const router = useRouter();
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [deleting, setDeleting] = useState<OwnItem | null>(null);
  const [appealing, setAppealing] = useState<OwnItem | null>(null);
  const [editing, setEditing] = useState<OwnItem | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [submitted, setSubmitted] = useState<Set<string>>(() => new Set());
  const [removed, setRemoved] = useState<Set<string>>(() => new Set());
  const [opened] = useState(() => new Date());
  const opener = useRef<HTMLButtonElement | null>(null);

  // Edit and appeal share one dialog across several rows. Each dismissal belongs
  // to the exact button that opened it, even when a touch did not focus that button.
  function restoreFocus(event: Event) {
    const button = opener.current;
    opener.current = null;
    if (!button?.isConnected || button.disabled || document.activeElement !== document.body) return;
    event.preventDefault();
    button.focus();
  }

  function edit(button: HTMLButtonElement, item: OwnItem) {
    opener.current = button;
    setEditing(item);
  }

  const editor = { locale, onClose: () => setEditing(null), onCloseAutoFocus: restoreFocus };

  async function remove(item: OwnItem) {
    if (busy) return;
    setBusy(true);
    setProblem(null);
    const r = await bff(`me/contributions/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    setBusy(false);
    if (r.ok) {
      setRemoved((previous) => new Set(previous).add(item.id));
      setDeleting(null);
      router.refresh();
    } else setProblem(r.problem);
  }
  async function appeal(item: OwnItem) {
    if (
      busy ||
      problem?.status === 409 ||
      !item.case_id ||
      submitted.has(item.case_id) ||
      item.appeal_pending ||
      item.can_appeal === false
    )
      return;
    const caseId = item.case_id;
    setBusy(true);
    setProblem(null);
    const r = await bff("appeals", { body: { case_id: caseId, explanation: text.trim() } });
    setBusy(false);
    if (r.ok) {
      setSubmitted((previous) => new Set(previous).add(caseId));
      setAppealing(null);
      setText("");
      router.refresh();
    } else {
      setProblem({ ...r.problem, status: r.status });
      if (r.status === 409) router.refresh();
    }
  }

  const active = items.filter((item) => !removed.has(item.id));
  if (!active.length)
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-dashed border-border p-4 text-sm text-muted">
        {t("noContributions")}
        <Button asChild size="sm" variant="secondary">
          <Link href={add as never}>
            <Plus aria-hidden /> {t("contributeMore")}
          </Link>
        </Button>
      </div>
    );
  return (
    <>
      <ul className="space-y-3">
        {active.map((item) => {
          const status = item.status;
          const label = (() => {
            try {
              return t(`statusValue.${status}` as never);
            } catch {
              return status;
            }
          })();
          const pending = item.appeal_pending || (!!item.case_id && submitted.has(item.case_id));
          const canAppeal =
            !!item.case_id &&
            !pending &&
            item.can_appeal !== false &&
            ["rejected", "removed", "needs_changes"].includes(status);
          const canEdit =
            !pending &&
            ["published", "needs_changes", "pending_moderation", "scheduled"].includes(status) &&
            (item.kind === "review"
              ? item.can_edit !== false
              : item.kind === "interview" && item.can_edit === true && !!item.version && !!item.difficulty);
          const summary =
            item.kind === "review"
              ? item.pros
              : item.kind === "interview"
                ? item.description || item.questions?.[0]
                : null;
          return (
            <li
              key={item.id}
              className="space-y-2 rounded-lg border border-border bg-surface p-4"
              data-testid={`contribution-${item.kind}`}
            >
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={TONE[status] ?? "neutral"}>{label}</Badge>
                <span className="font-medium">
                  {item.kind === "salary"
                    ? `${t("salaries")} · ${item.base_net ? money(item.base_net.amount, item.base_net.currency, locale) : item.base_gross ? money(item.base_gross.amount, item.base_gross.currency, locale) : ""}`
                    : item.kind === "review"
                      ? t("reviews")
                      : t("interviews")}
                </span>
                {item.period ? <span className="text-sm text-muted">{monthLabel(item.period, locale)}</span> : null}
                {item.season ? <span className="text-sm text-muted">{item.season}</span> : null}
              </div>
              {summary ? (
                <p dir="auto" className="line-clamp-2 break-words text-sm text-muted">
                  {summary}
                </p>
              ) : null}
              {item.reason || item.reason_code ? (
                <p className="text-sm">
                  {t("reason")}: {item.reason ?? item.reason_code}
                </p>
              ) : null}
              {item.edit_until ? (
                <p className="text-xs text-muted">
                  {t("editUntil")}: {day(item.edit_until, locale)}
                </p>
              ) : null}
              {pending ? (
                <p role="status" className="text-sm text-muted">
                  {t("appealPending")}
                </p>
              ) : null}
              <div className="flex flex-wrap gap-2">
                {canEdit ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    aria-haspopup="dialog"
                    onClick={(e) => edit(e.currentTarget, item)}
                  >
                    <Pencil aria-hidden /> {item.kind === "interview" ? t("editInterview") : t("edit")}
                  </Button>
                ) : null}
                {item.kind === "salary" && !!item.edit_until && new Date(item.edit_until) > opened ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    aria-haspopup="dialog"
                    onClick={(e) => edit(e.currentTarget, item)}
                  >
                    <Pencil aria-hidden /> {t("editSalary")}
                  </Button>
                ) : null}
                {canAppeal ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    aria-haspopup="dialog"
                    onClick={(event) => {
                      opener.current = event.currentTarget;
                      setProblem(null);
                      setText("");
                      setAppealing(item);
                    }}
                  >
                    <Scale aria-hidden /> {t("appeal")}
                  </Button>
                ) : null}
                {item.can_delete !== false ? (
                  <ConfirmDialog
                    open={deleting?.id === item.id}
                    trigger={
                      <Button size="sm" variant="ghost">
                        <Trash2 aria-hidden /> {tc("delete")}
                      </Button>
                    }
                    onOpenChange={(open) => {
                      if (busy) return;
                      setProblem(null);
                      setDeleting(open ? item : null);
                    }}
                    loading={busy}
                    title={t("deleteOne")}
                    description={t("deleteOneNote")}
                    confirmLabel={tc("delete")}
                    cancelLabel={tc("cancel")}
                    tone="danger"
                    onConfirm={() => remove(item)}
                  >
                    {deleting?.id === item.id && problem ? <ProblemAlert problem={problem} /> : null}
                  </ConfirmDialog>
                ) : null}
              </div>
            </li>
          );
        })}
      </ul>
      <Dialog open={!!appealing} onOpenChange={(open) => !busy && !open && setAppealing(null)}>
        <DialogContent onCloseAutoFocus={restoreFocus}>
          <DialogHeader>
            <DialogTitle>{t("appeal")}</DialogTitle>
            <DialogDescription>{t("appealNote")}</DialogDescription>
          </DialogHeader>
          <ProblemAlert problem={problem} />
          <Field label={t("appealWhy")}>
            <Textarea
              rows={4}
              maxLength={2000}
              disabled={busy}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          </Field>
          <DialogFooter>
            <Button
              loading={busy}
              disabled={problem?.status === 409 || text.trim().length < 10}
              onClick={() => appealing && void appeal(appealing)}
            >
              <Send aria-hidden /> {tc("submit")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {editing?.kind === "salary" ? <EditSalary key={editing.id} item={editing} {...editor} /> : null}
      {editing?.kind === "review" ? <EditReview key={editing.id} item={editing} {...editor} /> : null}
      {editing?.kind === "interview" ? <EditInterview key={editing.id} item={editing} {...editor} /> : null}
    </>
  );
}
