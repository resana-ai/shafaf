"use client";

import { Button } from "@resana/ui/button";
import { CreditCard, Download, RefreshCw } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff } from "@/lib/client";

export function ReportActions({
  id,
  ready,
  unpaid = false,
  annual = false,
}: {
  id: string;
  ready: boolean;
  unpaid?: boolean;
  annual?: boolean;
}) {
  const t = useTranslations("employer");
  const router = useRouter();
  const locale = useLocale();
  const [paying, setPaying] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-3">
        {ready ? (
          <Button
            type="button"
            onClick={async () => {
              setProblem(null);
              const r = await bff<{ url: string }>(`employer/benchmark-reports/${id}/download?format=pdf`);
              if (r.ok && r.data) window.open(r.data.url, "_blank", "noopener");
              else setProblem(r.problem);
            }}
          >
            <Download aria-hidden className="size-4" />
            {t("download")}
          </Button>
        ) : null}
        {unpaid ? (
          <Button
            type="button"
            loading={paying}
            onClick={async () => {
              setPaying(true);
              setProblem(null);
              const r = await bff<{ url: string }>(`employer/benchmark-reports/${id}/checkout`, {
                method: "POST",
                body: {},
              });
              if (r.ok && r.data) window.location.assign(r.data.url);
              else {
                setPaying(false);
                setProblem(r.problem);
              }
            }}
          >
            <CreditCard aria-hidden className="size-4" />
            {t("payReport")}
          </Button>
        ) : null}
        {ready && annual ? (
          <Button
            type="button"
            variant="secondary"
            onClick={async () => {
              setProblem(null);
              const r = await bff<{ id: string }>(`employer/benchmark-reports/${id}/refresh`, {
                method: "POST",
                body: {},
              });
              if (r.ok && r.data) router.push(`${locale === "en" ? "/en" : ""}/employer/benchmarks/${r.data.id}`);
              else setProblem(r.problem);
            }}
          >
            <RefreshCw aria-hidden className="size-4" />
            {t("refresh")}
          </Button>
        ) : null}
      </div>
      <ProblemAlert problem={problem} />
    </div>
  );
}
