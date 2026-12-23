"use client";

import { ArrowLeft, Pencil } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Checkbox } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Label, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { Steps } from "@resana/ui/steps";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { EntityPicker, type Pick } from "@/components/forms/role-picker";
import { PiiPreview } from "@/components/forms/pii-preview";
import { Chips, ProblemAlert } from "@/components/forms/ui";
import { Link } from "@/i18n/navigation";
import { type ApiProblem, bff, fieldErrors, newKey } from "@/lib/client";
import { digits, FAMILY_IDS, mayDisplayJobDetails, RATING_KEYS } from "@/lib/format";

interface Props {
  locale: "fa" | "en";
  initialCompany?: Pick | null;
}

/** Company review: who you are (loosely), the seven ratings, the text, then exactly what a reader sees, then consent. */
export function ReviewForm({ locale, initialCompany = null }: Props) {
  const t = useTranslations("form");
  const tc = useTranslations("common");
  const tco = useTranslations("company");
  const tr = useTranslations("rating");
  const tf = useTranslations("families");
  const [step, setStep] = useState(0);
  const [company, setCompany] = useState<Pick | null>(initialCompany);
  const [status, setStatus] = useState<"current" | "former">("current");
  const [family, setFamily] = useState("");
  const [tenure, setTenure] = useState("");
  const [ratings, setRatings] = useState<Record<string, number>>({});
  const [pros, setPros] = useState("");
  const [cons, setCons] = useState("");
  const [advice, setAdvice] = useState("");
  const [terms, setTerms] = useState(false);
  const [anon, setAnon] = useState(false);
  const [blocking, setBlocking] = useState(true);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ id: string; status: string; note?: string } | null>(null);
  const key = useRef(newKey());

  const possible = mayDisplayJobDetails(company?.size_band);
  const tenureKey = tenure === "<1" ? "lt1" : tenure === "5+" ? "5plus" : tenure;
  const complete = RATING_KEYS.every((k) => ratings[k]);

  function next() {
    setErrors({});
    setProblem(null);
    if (step === 0) {
      if (!company) return setErrors({ company: t("pickCompany") });
      return setStep(1);
    }
    if (step === 1) {
      const e: Record<string, string> = {};
      if (!complete) e.ratings = t("ratingsNeeded");
      if (pros.trim().length < 30) e.pros = t("minChars", { n: digits(30, locale) });
      if (cons.trim().length < 30) e.cons = t("minChars", { n: digits(30, locale) });
      if (Object.keys(e).length) return setErrors(e);
      setBlocking(true);
      setTerms(false);
      setAnon(false);
      return setStep(2);
    }
  }

  async function submit() {
    if (!company || busy || blocking || !terms || !anon) return;
    setBusy(true);
    setProblem(null);
    const r = await bff<{ id: string; status: string; note?: string }>(`companies/${company.slug}/reviews`, {
      body: {
        employment_status: status,
        role_family: possible ? family || null : null,
        tenure_band: possible ? tenure || null : null,
        ratings,
        pros,
        cons,
        advice: advice || null,
        consent: { terms, anonymous_publication: anon },
      },
      idempotencyKey: key.current,
    });
    setBusy(false);
    if (r.ok && r.data) return setDone(r.data);
    setProblem(r.problem);
    setErrors(fieldErrors(r.problem));
    if (r.problem?.code === "pii-blocked") setBlocking(true);
  }

  if (done) {
    return (
      <div className="space-y-4" data-testid="review-accepted">
        <Alert tone="success" title={t("submitted")}>
          <p>{done.note ?? t("delay")}</p>
        </Alert>
        <p className="text-sm text-muted">
          {t("editLater")}{" "}
          <Link href="/me/contributions" className="underline">
            {t("myContributions")}
          </Link>
        </p>
      </div>
    );
  }

  return (
    <form
      noValidate
      className="space-y-6"
      onSubmit={(event) => {
        event.preventDefault();
        if (step < 2) next();
        else if (terms && anon && !blocking) void submit();
      }}
    >
      <Steps
        current={step}
        locale={locale}
        steps={[
          { id: "who", label: t("company") },
          { id: "text", label: t("reviewText") },
          { id: "send", label: t("review") },
        ]}
      />
      <ProblemAlert problem={problem} shown={["company", "ratings", "pros", "cons"]} />
      {step === 0 ? (
        <div className="space-y-5">
          <Field label={t("company")} required error={errors.company}>
            <EntityPicker
              kind="companies"
              locale={locale}
              value={company}
              onChange={setCompany}
              placeholder={t("pickCompany")}
            />
          </Field>
          <Field label={t("employmentStatus")}>
            <Chips
              name="status"
              label={t("employmentStatus")}
              value={status}
              onChange={setStatus}
              options={[
                { value: "current", label: tco("current") },
                { value: "former", label: tco("former") },
              ]}
            />
          </Field>
          {company && !possible ? (
            <p className="text-sm text-muted">{tco("smallCompanyNote")}</p>
          ) : (
            <>
              <Field label={t("family")} optional>
                <NativeSelect value={family} onChange={(e) => setFamily(e.target.value)}>
                  <option value="">—</option>
                  {FAMILY_IDS.map((f) => (
                    <option key={f} value={f}>
                      {tf(f as never)}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
              <Field label={t("tenure")} optional>
                <Chips
                  name="tenure"
                  label={t("tenure")}
                  value={tenure}
                  onChange={setTenure}
                  options={[
                    { value: "<1", label: t("tenureValue.lt1") },
                    { value: "1-3", label: t("tenureValue.1-3") },
                    { value: "3-5", label: t("tenureValue.3-5") },
                    { value: "5+", label: t("tenureValue.5plus") },
                  ]}
                />
              </Field>
            </>
          )}
          <p className="text-sm text-muted">
            {t("companyMissing")}{" "}
            <Link href="/companies" className="underline">
              {tco("suggest")}
            </Link>
          </p>
        </div>
      ) : null}
      {step === 1 ? (
        <div className="space-y-5">
          <fieldset className="space-y-3">
            <legend className="font-semibold">{t("ratings")}</legend>
            {errors.ratings ? (
              <p role="alert" className="text-sm text-danger-fg">
                {errors.ratings}
              </p>
            ) : null}
            {RATING_KEYS.map((k) => (
              <div key={k} className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm">{tr(k)}</span>
                <Chips
                  name={`rate-${k}`}
                  label={tr(k)}
                  value={ratings[k] ? String(ratings[k]) : ""}
                  onChange={(v) => setRatings({ ...ratings, [k]: Number(v) })}
                  options={[1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: digits(n, locale) }))}
                />
              </div>
            ))}
          </fieldset>
          <Field
            label={tco("pros")}
            required
            error={errors.pros}
            hint={`${digits(pros.length, locale)} / ${digits(3000, locale)}`}
          >
            <Textarea rows={5} maxLength={3000} value={pros} onChange={(e) => setPros(e.target.value)} />
          </Field>
          <Field
            label={tco("cons")}
            required
            error={errors.cons}
            hint={`${digits(cons.length, locale)} / ${digits(3000, locale)}`}
          >
            <Textarea rows={5} maxLength={3000} value={cons} onChange={(e) => setCons(e.target.value)} />
          </Field>
          <Field label={tco("advice")} optional>
            <Textarea rows={3} maxLength={3000} value={advice} onChange={(e) => setAdvice(e.target.value)} />
          </Field>
        </div>
      ) : null}
      {step === 2 ? (
        <div className="space-y-5">
          <section aria-labelledby="review-visibility" className="space-y-3 rounded-lg border border-border p-4">
            <h3 id="review-visibility" className="font-semibold">
              {t("companyPreview", { company: company?.label ?? "" })}
            </h3>
            <p className="text-sm text-muted">{t("publicReview")}</p>
            <dl className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
              {RATING_KEYS.map((key) => (
                <div key={key} className="flex justify-between gap-2">
                  <dt>{tr(key)}</dt>
                  <dd className="tabular-nums">
                    {digits(ratings[key] ?? 0, locale)} / {digits(5, locale)}
                  </dd>
                </div>
              ))}
            </dl>
            <p className="text-sm text-muted">{possible ? tco("groupNote") : tco("smallCompanyNote")}</p>
            {possible ? (
              <p className="text-sm">
                {t("conditionalFields")}{" "}
                {[
                  tco(status),
                  family ? tf(family as never) : null,
                  tenure ? t(`tenureValue.${tenureKey}` as never) : null,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            ) : null}
          </section>
          <PiiPreview pros={pros} cons={cons} advice={advice} onBlocking={setBlocking} disabled={busy} />
          {blocking ? (
            <Button type="button" variant="secondary" onClick={() => setStep(1)}>
              <Pencil aria-hidden /> {t("editText")}
            </Button>
          ) : null}
          <fieldset className="space-y-2" disabled={busy}>
            <div className="flex items-start gap-2">
              <Checkbox id="c-terms" checked={terms} onCheckedChange={(v) => setTerms(v === true)} />
              <Label htmlFor="c-terms">{t("consentTerms")}</Label>
            </div>
            <div className="flex items-start gap-2">
              <Checkbox id="c-anon" checked={anon} onCheckedChange={(v) => setAnon(v === true)} />
              <Label htmlFor="c-anon">{t("consentAnon")}</Label>
            </div>
          </fieldset>
          <p className="text-sm text-muted">{t("delay")}</p>
        </div>
      ) : null}
      <div className="flex justify-between gap-3">
        <Button type="button" variant="ghost" disabled={step === 0 || busy} onClick={() => setStep(step - 1)}>
          <ArrowLeft aria-hidden className="rtl:rotate-180" /> {tc("back")}
        </Button>
        <Button type="submit" loading={busy} disabled={step === 2 && (!terms || !anon || blocking)}>
          {step < 2 ? tc("next") : tc("submit")}
        </Button>
      </div>
    </form>
  );
}
