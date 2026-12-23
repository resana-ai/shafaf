"use client";

import { Button } from "@resana/ui/button";
import { useTranslations } from "next-intl";
import { useState, useSyncExternalStore } from "react";
import { currentLoginUrl } from "@/components/sign-in-here";
import { bff } from "@/lib/client";

const subscribe = () => () => undefined;
const signedIn = () => document.cookie.split("; ").some((part) => part === "shafaf_in=1");

/** «Report a summary error»: counted, never shown to the company. */
export function SummaryReport({ slug }: { slug: string }) {
  const t = useTranslations("company");
  const isIn = useSyncExternalStore(subscribe, signedIn, () => false);
  const [state, setState] = useState<"idle" | "sending" | "sent" | "failed">("idle");
  if (state === "sent")
    return (
      <p role="status" className="text-sm text-muted">
        {t("reportSent")}
      </p>
    );
  return (
    <Button
      type="button"
      size="sm"
      variant="ghost"
      loading={state === "sending"}
      onClick={async () => {
        if (!isIn) return window.location.assign(currentLoginUrl());
        setState("sending");
        const r = await bff(`companies/${encodeURIComponent(slug)}/summary/report`, { method: "POST", body: {} });
        setState(r.ok ? "sent" : "failed");
      }}
    >
      {state === "failed" ? t("reportFailed") : t("reportSummary")}
    </Button>
  );
}
