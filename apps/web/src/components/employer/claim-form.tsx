"use client";

import { Check, Send } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { OtpInput } from "@resana/ui/otp-input";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { EntityPicker, type Pick } from "@/components/forms/role-picker";
import { ProblemAlert } from "@/components/forms/ui";
import { Link } from "@/i18n/navigation";
import { type ApiProblem, bff, fieldErrors, newKey } from "@/lib/client";

interface Claim {
  id: string;
  status: string;
  method: string;
  needs: string | null;
}

/** Claim a page: a Core-verified company is automatic; otherwise a code to a work e-mail on the company's domain, then a moderator when anything is unusual. */
export function ClaimForm({ locale, initialCompany = null }: { locale: "fa" | "en"; initialCompany?: Pick | null }) {
  const t = useTranslations("employer");
  const tc = useTranslations("common");
  const [company, setCompany] = useState<Pick | null>(initialCompany);
  const [email, setEmail] = useState("");
  const [claim, setClaim] = useState<Claim | null>(null);
  const [code, setCode] = useState("");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const key = useRef(newKey());

  async function start() {
    if (!company) return setErrors({ company_id: t("pickCompany") });
    setBusy(true);
    setProblem(null);
    setErrors({});
    const r = await bff<Claim>("employer/claims", {
      body: { company_id: company.id, email: email || null },
      idempotencyKey: key.current,
    });
    setBusy(false);
    if (r.ok && r.data) setClaim(r.data);
    else {
      setProblem(r.problem);
      setErrors(fieldErrors(r.problem));
    }
  }
  async function confirm() {
    if (!claim) return;
    setBusy(true);
    setProblem(null);
    const r = await bff<Claim>(`employer/claims/${claim.id}/confirm`, { body: { code } });
    setBusy(false);
    if (r.ok && r.data) setClaim({ ...claim, ...r.data });
    else setProblem(r.problem);
  }

  if (claim?.status === "approved") {
    return (
      <Alert tone="success" title={t("claimApproved")} role="status" data-testid="claim-approved">
        <Link href="/employer" className="underline">
          {t("myPages")}
        </Link>
      </Alert>
    );
  }
  if (claim) {
    return (
      <div className="max-w-md space-y-4" data-testid="claim-pending">
        <Alert tone="info" title={t("claimPending")}>
          {claim.needs === "email_code"
            ? t("claimCodeSent")
            : claim.needs === "moderator"
              ? t("claimModerator")
              : t("claimNeedsEvidence")}
        </Alert>
        <ProblemAlert problem={problem} />
        {claim.needs === "email_code" ? (
          <form
            className="space-y-3"
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              void confirm();
            }}
          >
            <Field label={t("code")}>
              <OtpInput value={code} onChange={setCode} label={t("code")} />
            </Field>
            <Button type="submit" loading={busy} disabled={code.length !== 6}>
              <Check aria-hidden /> {t("confirm")}
            </Button>
          </form>
        ) : null}
      </div>
    );
  }
  return (
    <form
      className="max-w-md space-y-4"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        void start();
      }}
    >
      <ProblemAlert problem={problem && !Object.keys(errors).length ? problem : null} />
      <Field label={t("company")} required error={errors.company_id}>
        <EntityPicker
          kind="companies"
          locale={locale}
          value={company}
          onChange={setCompany}
          placeholder={t("pickCompany")}
        />
      </Field>
      <Field label={t("workEmail")} optional hint={t("workEmailHint")} error={errors.email}>
        <Input type="email" dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Button type="submit" loading={busy}>
        <Send aria-hidden /> {tc("submit")}
      </Button>
    </form>
  );
}
