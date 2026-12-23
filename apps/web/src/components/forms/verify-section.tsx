"use client";

import { Check, MessageSquareText } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { FileDrop } from "@resana/ui/file-drop";
import { Input } from "@resana/ui/input";
import { OtpInput } from "@resana/ui/otp-input";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff } from "@/lib/client";

/** Work e-mail one-time code or a payslip read in memory; both are optional and raise the weight of the report. */
export function VerifySection({ submissionId, locale }: { submissionId: string; locale: "fa" | "en" }) {
  const t = useTranslations("form");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [verification, setVerification] = useState<string | null>(null);
  const [state, setState] = useState<"idle" | "sent" | "ok">("idle");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);

  async function send() {
    setBusy(true);
    setProblem(null);
    const r = await bff<{ id: string }>(`salary-submissions/${submissionId}/verifications`, {
      body: { method: "work_email", email },
    });
    setBusy(false);
    if (!r.ok) return setProblem(r.problem);
    setVerification(r.data?.id ?? null);
    setState("sent");
  }

  async function confirm(value: string) {
    if (!verification) return;
    setBusy(true);
    setProblem(null);
    const r = await bff(`salary-submissions/${submissionId}/verifications/${verification}/confirm`, {
      body: { code: value },
    });
    setBusy(false);
    if (!r.ok) return setProblem(r.problem);
    setState("ok");
  }

  async function payslip(file: File) {
    setBusy(true);
    setProblem(null);
    const form = new FormData();
    form.set("method", "payslip");
    form.set("file", file);
    const r = await bff(`salary-submissions/${submissionId}/verifications`, { form });
    setBusy(false);
    if (!r.ok) return setProblem(r.problem);
    setState("ok");
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">{t("verifyNow")}</CardTitle>
        <CardDescription>
          {locale === "fa"
            ? "اختیاری است و گزارش شما را معتبرتر می‌کند."
            : "Optional; it raises the weight of your report."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <ProblemAlert problem={problem} />
        {state === "ok" ? (
          <Alert tone="success" role="status">
            {t("verified")}
          </Alert>
        ) : null}
        {state !== "ok" ? (
          <>
            <div className="space-y-3">
              <Field label={t("workEmail")}>
                <Input
                  type="email"
                  dir="ltr"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  disabled={state === "sent"}
                />
              </Field>
              {state === "idle" ? (
                <Button type="button" onClick={() => void send()} loading={busy} disabled={!email.includes("@")}>
                  <MessageSquareText aria-hidden /> {t("sendCode")}
                </Button>
              ) : (
                <div className="space-y-3">
                  <OtpInput
                    value={code}
                    onChange={setCode}
                    onComplete={(value) => void confirm(value)}
                    label={t("code")}
                  />
                  <Button type="button" onClick={() => void confirm(code)} loading={busy} disabled={code.length < 6}>
                    <Check aria-hidden /> {t("confirm")}
                  </Button>
                </div>
              )}
            </div>
            <div className="space-y-2">
              <p className="text-sm font-medium">{t("payslip")}</p>
              <p className="text-xs text-muted">{t("payslipNote")}</p>
              <FileDrop
                accept="application/pdf,image/png,image/jpeg"
                maxBytes={5_000_000}
                value={null}
                onChange={(file) => file && void payslip(file)}
                disabled={busy}
              />
            </div>
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}
