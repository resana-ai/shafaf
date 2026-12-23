"use client";

import { Send } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff } from "@/lib/client";

/** A role the taxonomy lacks goes to the skills queue; Shafaf never creates roles itself. */
export function SuggestRole({ initialTitle }: { initialTitle: string }) {
  const t = useTranslations("form");
  const tc = useTranslations("common");
  const [title, setTitle] = useState(initialTitle);
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const valid = title.trim().length >= 2 && title.trim().length <= 120;
  return (
    <details className="text-sm" open={!!initialTitle}>
      <summary className="cursor-pointer underline">{t("suggestRole")}</summary>
      <form
        className="mt-3 max-w-md space-y-3"
        noValidate
        onSubmit={async (e) => {
          e.preventDefault();
          if (!valid || state !== "idle") return;
          setProblem(null);
          setState("sending");
          const r = await bff("role-suggestions", { body: { title: title.trim() } });
          if (r.ok) setState("sent");
          else {
            setProblem(r.problem);
            setState("idle");
          }
        }}
      >
        <ProblemAlert problem={problem} />
        {state === "sent" ? (
          <p role="status">{t("suggestRoleSent")}</p>
        ) : (
          <>
            <Field label={t("roleTitle")}>
              <Input
                value={title}
                maxLength={120}
                disabled={state === "sending"}
                onChange={(e) => setTitle(e.target.value)}
              />
            </Field>
            <Button type="submit" size="sm" loading={state === "sending"} disabled={!valid}>
              <Send aria-hidden /> {tc("submit")}
            </Button>
          </>
        )}
      </form>
    </details>
  );
}
