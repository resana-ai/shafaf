"use client";

import { ListChecks } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { OtpInput } from "@resana/ui/otp-input";
import { SectionTitle } from "@resana/ui/section-title";
import { NativeSelect } from "@resana/ui/select";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { Chips, ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff, fieldErrors, newKey } from "@/lib/client";

/** «rev_…», «int_…», «rsp_…» from a pasted link or a bare id. */
export function parseTarget(text: string): { type: "review" | "interview" | "response"; id: string } | null {
  const match = /(rev|int|rsp)_[0-9A-Za-z]{6,40}/.exec(text.trim());
  if (!match) return null;
  return { type: match[1] === "rev" ? "review" : match[1] === "int" ? "interview" : "response", id: match[0] };
}

const BASES = ["personal_data", "criminal_allegation", "defamation", "court_order", "copyright", "other"] as const;

export function TakedownForm({ initialTarget = "" }: { initialTarget?: string }) {
  const t = useTranslations("legal");
  const tc = useTranslations("common");
  const [target, setTarget] = useState(initialTarget);
  const [requester, setRequester] = useState<"company" | "individual" | "authority">("individual");
  const [name, setName] = useState("");
  const [contact, setContact] = useState("");
  const [basis, setBasis] = useState<(typeof BASES)[number]>("personal_data");
  const [statement, setStatement] = useState("");
  const [challenge, setChallenge] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ id: string; token: string } | null>(null);
  const key = useRef(newKey());

  const parsed = parseTarget(target);

  async function sendCode() {
    setBusy(true);
    setProblem(null);
    setErrors({});
    if (!parsed) {
      setBusy(false);
      return setErrors({ target: t("targetInvalid") });
    }
    const r = await bff<{ challenge: string }>("takedown-requests/contact", { body: { contact } });
    setBusy(false);
    if (r.ok && r.data) setChallenge(r.data.challenge);
    else {
      setProblem(r.problem);
      setErrors(fieldErrors(r.problem));
    }
  }

  async function submit() {
    if (!parsed) return;
    setBusy(true);
    setProblem(null);
    const r = await bff<{ id: string; token: string }>("takedown-requests", {
      body: {
        target_type: parsed.type,
        target_id: parsed.id,
        requester_type: requester,
        requester_name: name || null,
        contact,
        challenge,
        code,
        legal_basis: basis,
        statement,
      },
      idempotencyKey: key.current,
    });
    setBusy(false);
    if (r.ok && r.data) setDone(r.data);
    else {
      setProblem(r.problem);
      setErrors(fieldErrors(r.problem));
    }
  }

  if (done) {
    return (
      <div className="space-y-3" data-testid="takedown-received">
        <Alert tone="success" title={t("submitted")}>
          <p>{t("sla")}</p>
          <p className="mt-2">
            {t("token")}:{" "}
            <code className="num-latin break-all" data-testid="takedown-token">
              {done.token}
            </code>
          </p>
          <p>
            ID: <code className="num-latin">{done.id}</code>
          </p>
        </Alert>
        <TakedownStatus initialId={done.id} initialToken={done.token} />
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <form
        className="space-y-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (challenge) void submit();
          else void sendCode();
        }}
      >
        <ProblemAlert problem={problem && !Object.keys(errors).length ? problem : null} />
        <Field label={t("target")} required error={errors.target ?? errors.target_id} hint={t("targetHint")}>
          <Input dir="ltr" value={target} onChange={(e) => setTarget(e.target.value)} />
        </Field>
        <Field label={t("requester")}>
          <Chips
            name="req"
            label={t("requester")}
            value={requester}
            onChange={setRequester}
            options={[
              { value: "individual", label: t("individual") },
              { value: "company", label: t("company") },
              { value: "authority", label: t("authority") },
            ]}
          />
        </Field>
        <Field label={t("name")} optional>
          <Input value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label={t("basisLabel")}>
          <NativeSelect value={basis} onChange={(e) => setBasis(e.target.value as (typeof BASES)[number])}>
            {BASES.map((b) => (
              <option key={b} value={b}>
                {t(`basis.${b}`)}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label={t("statement")} required error={errors.statement} hint={t("statementHint")}>
          <Textarea rows={6} maxLength={4000} value={statement} onChange={(e) => setStatement(e.target.value)} />
        </Field>
        <Field label={t("contact")} required error={errors.contact}>
          <Input
            type="email"
            dir="ltr"
            value={contact}
            onChange={(e) => setContact(e.target.value)}
            disabled={!!challenge}
          />
        </Field>
        {challenge ? (
          <Field label={t("code")} required hint={t("codeHint")}>
            <OtpInput value={code} onChange={setCode} label={t("code")} />
          </Field>
        ) : null}
        <Button
          type="submit"
          loading={busy}
          disabled={challenge ? code.length !== 6 : statement.length < 20 || !contact}
        >
          {challenge ? tc("submit") : t("sendCode")}
        </Button>
      </form>
      <hr className="border-border" />
      <TakedownStatus />
    </div>
  );
}

/** The requester follows a case with the tracking code only. */
function TakedownStatus({ initialId = "", initialToken = "" }: { initialId?: string; initialToken?: string }) {
  const t = useTranslations("legal");
  const [id, setId] = useState(initialId);
  const [token, setToken] = useState(initialToken);
  const [state, setState] = useState<{ state?: string; decision?: string | null; sla_due_at?: string | null } | null>(
    null,
  );
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  return (
    <form
      className="space-y-3"
      noValidate
      onSubmit={async (event) => {
        event.preventDefault();
        setProblem(null);
        setState(null);
        const r = await bff<{ state: string; decision: string | null; sla_due_at: string | null }>(
          `takedown-requests/${encodeURIComponent(id.trim())}`,
          { headers: { "X-Requester-Token": token.trim() } },
        );
        if (r.ok) setState(r.data);
        else setProblem(r.problem);
      }}
    >
      <SectionTitle className="text-lg font-semibold">{t("statusTitle")}</SectionTitle>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="ID">
          <Input dir="ltr" value={id} onChange={(e) => setId(e.target.value)} />
        </Field>
        <Field label={t("token")}>
          <Input dir="ltr" value={token} onChange={(e) => setToken(e.target.value)} />
        </Field>
      </div>
      <Button type="submit" variant="secondary" size="sm" disabled={!id || !token}>
        <ListChecks aria-hidden /> {t("check")}
      </Button>
      <ProblemAlert problem={problem} />
      {state ? (
        <p role="status" className="text-sm">
          {t("stateIs")}: <strong>{state.state}</strong>
          {state.decision ? ` · ${state.decision}` : ""}
        </p>
      ) : null}
    </form>
  );
}
