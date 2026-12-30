"use client";

import { Button } from "@resana/ui/button";
import { useTranslations } from "next-intl";
import { type ReactNode, useRef, useState, useSyncExternalStore } from "react";
import { currentLoginUrl } from "@/components/sign-in-here";
import { bff, newKey } from "@/lib/client";

const subscribe = () => () => undefined;
const signedIn = () => document.cookie.split("; ").some((part) => part === "shafaf_in=1");

/** «Report a summary error»: counted, never shown to the company. */
export function SummaryReport({ slug, children }: { slug: string; children?: ReactNode }) {
  const t = useTranslations("company");
  const isIn = useSyncExternalStore(subscribe, signedIn, () => false);
  const key = useRef<string | null>(null);
  const [state, setState] = useState<"idle" | "sending" | "sent" | "failed" | "unavailable">("idle");
  if (state === "unavailable")
    return (
      <p role="status" className="text-sm text-muted">
        {t("summaryUnavailable")}
      </p>
    );
  return (
    <>
      {children}
      {state === "sent" ? (
        <p role="status" className="text-sm text-muted">
          {t("reportSent")}
        </p>
      ) : (
        <Button
          type="button"
          size="sm"
          variant="ghost"
          loading={state === "sending"}
          onClick={async () => {
            if (!isIn) return window.location.assign(currentLoginUrl());
            setState("sending");
            key.current ??= newKey();
            const r = await bff<{ status: string }>(`companies/${encodeURIComponent(slug)}/summary/report`, {
              method: "POST",
              body: {},
              idempotencyKey: key.current,
            });
            if (r.status === 404) setState("unavailable");
            else setState(r.status === 202 && r.data?.status === "received" ? "sent" : "failed");
          }}
        >
          {state === "failed" ? t("reportFailed") : t("reportSummary")}
        </Button>
      )}
    </>
  );
}
