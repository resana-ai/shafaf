"use client";

import { Check, WandSparkles } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { SectionTitle } from "@resana/ui/section-title";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { bff } from "@/lib/client";

export interface Preview {
  spans: { start: number; end: number; kind: string; severity: "block" | "review" }[];
  blocking: boolean;
  masked_preview: string;
  needs_review: boolean;
  rewrite: string | null;
  ai_available: boolean;
}

// Never let an incomplete response turn an unknown privacy decision into permission to publish.
function validPreview(data: Preview | null): data is Preview {
  return (
    !!data &&
    typeof data.masked_preview === "string" &&
    typeof data.blocking === "boolean" &&
    Array.isArray(data.spans) &&
    data.spans.every(
      (span) => span && typeof span.kind === "string" && (span.severity === "block" || span.severity === "review"),
    ) &&
    (data.blocking || !data.spans.some((span) => span.severity === "block")) &&
    (data.rewrite == null || typeof data.rewrite === "string")
  );
}

/**
 * Exactly what a reader will see, with personal data found by the rules marked before anything is stored.
 * An AI rewrite is only a suggestion the author may accept; it is offered only when a model answers.
 */
export function PiiPreview({
  pros,
  cons,
  advice,
  questions,
  onBlocking,
  onApply,
  disabled = false,
}: {
  pros?: string;
  cons?: string;
  advice?: string;
  questions?: string[];
  onBlocking: (blocking: boolean) => void;
  onApply?: (text: string) => void;
  disabled?: boolean;
}) {
  const t = useTranslations("form");
  const tc = useTranslations("common");
  const active = useRef(true);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [busy, setBusy] = useState(false);
  const requested = useRef(false);

  async function load(rewrite: boolean) {
    onBlocking(true);
    setBusy(true);
    const r = await bff<Preview>("reviews/preview", {
      body: { pros: pros ?? "", cons: cons ?? "", advice: advice || null, questions: questions ?? [], rewrite },
    });
    if (!active.current) return;
    setBusy(false);
    if (r.ok && validPreview(r.data)) {
      setPreview(r.data);
      setState("ready");
      onBlocking(r.data.blocking);
    } else setState("failed");
  }
  useEffect(() => {
    active.current = true;
    if (!requested.current) {
      requested.current = true;
      void load(false);
    }
    return () => {
      active.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (state === "loading")
    return (
      <p role="status" className="text-sm text-muted">
        {t("previewLoading")}
      </p>
    );
  if (state === "failed" || !preview)
    return (
      <div className="space-y-2">
        <Alert tone="warning">{t("previewFailed")}</Alert>
        <Button type="button" variant="secondary" disabled={disabled} loading={busy} onClick={() => void load(false)}>
          {tc("retry")}
        </Button>
      </div>
    );
  return (
    <section className="space-y-3" aria-labelledby="preview-h" data-testid="pii-preview">
      <SectionTitle as="h3" id="preview-h" className="font-semibold">
        {t("preview")}
      </SectionTitle>
      <p className="text-sm text-muted">{t("previewNote")}</p>
      {preview.spans.length ? (
        <Alert tone={preview.blocking ? "danger" : "warning"} title={t("piiFound")} role="alert">
          <ul className="list-disc ps-5">
            {[...new Set(preview.spans.map((s) => s.kind))].map((kind) => (
              <li key={kind}>{t(`pii.${kind}` as never)}</li>
            ))}
          </ul>
          {preview.blocking ? <p className="mt-1 font-medium">{t("piiBlock")}</p> : null}
        </Alert>
      ) : (
        <Alert tone="success" role="status">
          {t("piiNone")}
        </Alert>
      )}
      <pre className="whitespace-pre-wrap rounded-md border border-border bg-surface-2 p-3 text-sm" dir="auto">
        {preview.masked_preview}
      </pre>
      {preview.needs_review ? (
        <div className="space-y-2">
          {preview.rewrite ? (
            <>
              <p className="text-sm font-medium">{t("rewriteSuggested")}</p>
              <pre className="whitespace-pre-wrap rounded-md border border-ai bg-ai-soft p-3 text-sm" dir="auto">
                {preview.rewrite}
              </pre>
              {onApply ? (
                <Button type="button" size="sm" disabled={disabled} onClick={() => onApply(preview.rewrite ?? "")}>
                  <Check aria-hidden /> {t("rewriteApply")}
                </Button>
              ) : null}
            </>
          ) : (
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={disabled}
              loading={busy}
              onClick={() => void load(true)}
            >
              <WandSparkles aria-hidden /> {t("rewrite")}
            </Button>
          )}
          {!preview.rewrite && !preview.ai_available && busy === false && preview.rewrite === null ? (
            <p className="text-xs text-muted">{t("noRewrite")}</p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
