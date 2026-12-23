"use client";

import { Send, Trash2, X } from "lucide-react";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { RefineText } from "@resana/ui/refine";
import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff } from "@/lib/client";

export interface Reply {
  id: string;
  status: string;
  body: string;
  signature: string | null;
  edited: boolean;
  version: number;
}

const REPLY_LIMIT = 3000;

/** The official reply to one review or interview: written, edited or deleted by an owner or editor; it passes content review before it shows. */
export function ReplyBox({
  companyId,
  kind,
  targetId,
  reply,
  defaultSignature,
}: {
  companyId: string;
  kind: "review" | "interview";
  targetId: string;
  reply: Reply | null;
  defaultSignature: string;
}) {
  const t = useTranslations("employer");
  const tc = useTranslations("common");
  const router = useRouter();
  const locale = useLocale() === "fa" ? "fa" : "en";
  const [open, setOpen] = useState(false);
  const [body, setBody] = useState(reply?.body ?? "");
  const [signature, setSignature] = useState(reply?.signature ?? defaultSignature);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    setProblem(null);
    const r = reply
      ? await bff(`employer/responses/${reply.id}`, {
          method: "PATCH",
          body: { body, signature: signature || null },
          headers: { "If-Match": `"${reply.version}"` },
        })
      : await bff(`employer/companies/${companyId}/responses`, {
          body: { [kind === "review" ? "review_id" : "interview_id"]: targetId, body, signature: signature || null },
        });
    setBusy(false);
    if (r.ok) {
      setOpen(false);
      router.refresh();
    } else setProblem(r.problem);
  }
  async function remove() {
    if (!reply) return;
    const r = await bff(`employer/responses/${reply.id}`, { method: "DELETE" });
    if (r.ok) router.refresh();
    else setProblem(r.problem);
  }

  if (!open) {
    return (
      <div className="space-y-2">
        {reply ? (
          <div className="rounded-md border-s-4 border-brand bg-surface-2 p-3 text-sm">
            <p className="mb-1 flex items-center gap-2 font-semibold">
              {t("reply")}{" "}
              <Badge tone={reply.status === "published" ? "success" : "info"}>
                {t(`replyStatus.${reply.status}` as never)}
              </Badge>
              {reply.edited ? <Badge>{t("edited")}</Badge> : null}
            </p>
            <p className="whitespace-pre-line">{reply.body}</p>
          </div>
        ) : null}
        <div className="flex gap-2">
          <Button
            size="sm"
            variant={reply ? "secondary" : "primary"}
            onClick={() => setOpen(true)}
            data-testid="reply-open"
          >
            {reply ? t("editReply") : t("reply")}
          </Button>
          {reply ? (
            <Button size="sm" variant="ghost" onClick={() => void remove()}>
              <Trash2 aria-hidden /> {tc("delete")}
            </Button>
          ) : null}
        </div>
        <ProblemAlert problem={problem} />
      </div>
    );
  }
  return (
    <form
      className="space-y-3 rounded-md border border-border p-3"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <ProblemAlert problem={problem} />
      <Field label={t("reply")} hint={t("replyHint")}>
        <Textarea rows={5} maxLength={REPLY_LIMIT} value={body} onChange={(e) => setBody(e.target.value)} />
      </Field>
      <RefineText
        product="shafaf"
        surface="company-reply"
        field="A company's public reply to a review"
        locale={locale}
        endpoint="/api/copilot"
        read={() => body}
        write={setBody}
        maxLength={REPLY_LIMIT}
      />
      <Field label={t("signature")} optional>
        <Input value={signature} maxLength={120} onChange={(e) => setSignature(e.target.value)} />
      </Field>
      <div className="flex gap-2">
        <Button type="submit" size="sm" loading={busy} disabled={body.trim().length < 10}>
          <Send aria-hidden /> {t("send")}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>
          <X aria-hidden /> {tc("cancel")}
        </Button>
      </div>
    </form>
  );
}
