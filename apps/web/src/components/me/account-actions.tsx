"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { Briefcase, Download, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff } from "@/lib/client";

/** First-job access, a copy of your data, and the one-step delete of everything you contributed (confirmed by typing a word). */
export function AccountActions({ firstJobAvailable }: { firstJobAvailable: boolean }) {
  const t = useTranslations("me");
  const tc = useTranslations("common");
  const router = useRouter();
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);

  async function firstJob() {
    setBusy(true);
    setProblem(null);
    setMessage(null);
    const r = await bff("me/access/first-job", { method: "POST", body: {} });
    setBusy(false);
    if (r.ok) {
      setMessage(t("firstJobGranted"));
      router.refresh();
    } else setProblem(r.problem);
  }
  async function download() {
    if (busy) return;
    setBusy(true);
    setProblem(null);
    setMessage(null);
    const r = await bff<unknown>("me/export");
    setBusy(false);
    if (!r.ok || r.data === null) return setProblem(r.problem ?? { code: "network" });
    const blob = new Blob([JSON.stringify(r.data, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "shafaf-my-data.json";
    a.click();
    URL.revokeObjectURL(a.href);
  }
  async function deleteAll() {
    if (busy) return;
    setBusy(true);
    setProblem(null);
    setMessage(null);
    const r = await bff("me/contributions", { method: "DELETE", body: { confirm } });
    setBusy(false);
    if (r.ok) {
      setMessage(t("deleted"));
      setConfirm("");
      router.refresh();
    } else setProblem(r.problem);
  }

  return (
    <div className="space-y-6">
      <ProblemAlert problem={problem} />
      {message ? (
        <Alert tone="success" role="status">
          {message}
        </Alert>
      ) : null}
      <div className="flex flex-wrap gap-3">
        {firstJobAvailable ? (
          <Button type="button" variant="secondary" loading={busy} onClick={() => void firstJob()}>
            <Briefcase aria-hidden /> {t("firstJob")}
          </Button>
        ) : null}
        <Button type="button" variant="ghost" disabled={busy} onClick={() => void download()}>
          <Download aria-hidden className="size-4" />
          {t("export")}
        </Button>
      </div>
      {firstJobAvailable ? <p className="text-sm text-muted">{t("firstJobNote")}</p> : null}
      <details className="rounded-lg border border-danger/40 p-4">
        <summary className="cursor-pointer font-medium text-danger-fg">{t("deleteAll")}</summary>
        <form
          className="mt-3 max-w-sm space-y-3"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (confirm === "DELETE") void deleteAll();
          }}
        >
          <p className="text-sm text-muted">{t("deleteAllNote")}</p>
          <Field label={t("deleteAllConfirm")}>
            <Input
              dir="ltr"
              disabled={busy}
              value={confirm}
              onChange={(e) => {
                setConfirm(e.target.value);
                setMessage(null);
                setProblem(null);
              }}
              autoComplete="off"
            />
          </Field>
          <Button type="submit" variant="danger" loading={busy} disabled={confirm !== "DELETE"}>
            <Trash2 aria-hidden /> {tc("delete")}
          </Button>
        </form>
      </details>
    </div>
  );
}
