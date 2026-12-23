"use client";

import { ArrowLeft, Plus, Send, ShieldCheck } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Checkbox } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input, Label, Textarea } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { EntityPicker, type Pick } from "@/components/forms/role-picker";
import { PiiPreview } from "@/components/forms/pii-preview";
import { Chips, ProblemAlert } from "@/components/forms/ui";
import { Link } from "@/i18n/navigation";
import { type ApiProblem, bff, fieldErrors, newKey } from "@/lib/client";
import { bandText, digits } from "@/lib/format";

const STAGES = ["phone_screen", "technical", "take_home", "manager", "hr", "offer"] as const;
const DURATIONS = ["<1w", "1-2w", "2-4w", "1-2m", "2m+"] as const;
const OUTCOMES = ["offer", "no_offer", "withdrew", "no_response"] as const;

export function InterviewForm({
  locale,
  initialCompany = null,
}: {
  locale: "fa" | "en";
  initialCompany?: Pick | null;
}) {
  const t = useTranslations("form");
  const tc = useTranslations("common");
  const tco = useTranslations("company");
  const [company, setCompany] = useState<Pick | null>(initialCompany);
  const [role, setRole] = useState<Pick | null>(null);
  const [stages, setStages] = useState<string[]>([]);
  const [duration, setDuration] = useState<string>("2-4w");
  const [difficulty, setDifficulty] = useState("3");
  const [outcome, setOutcome] = useState<string>("offer");
  const [questions, setQuestions] = useState<string[]>([""]);
  const [salaryStage, setSalaryStage] = useState("");
  const [rating, setRating] = useState("");
  const [description, setDescription] = useState("");
  const [terms, setTerms] = useState(false);
  const [anon, setAnon] = useState(false);
  const [blocking, setBlocking] = useState(true);
  const [previewing, setPreviewing] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const key = useRef(newKey());
  const cleaned = questions.map((q) => q.trim()).filter(Boolean);

  async function submit() {
    if (!company) return setErrors({ company: t("pickCompany") });
    if (!stages.length) return setErrors({ stages: t("stagesNeeded") });
    setBusy(true);
    setProblem(null);
    setErrors({});
    const r = await bff(`companies/${company.slug}/interviews`, {
      body: {
        role_id: role?.id ?? null,
        stages,
        duration_band: duration,
        difficulty: Number(difficulty),
        outcome,
        questions: cleaned,
        salary_discussed_at_stage: salaryStage || null,
        experience_rating: rating ? Number(rating) : null,
        description: description || null,
        consent: { terms, anonymous_publication: anon },
      },
      idempotencyKey: key.current,
    });
    setBusy(false);
    if (r.ok) return setDone(true);
    setProblem(r.problem);
    setErrors(fieldErrors(r.problem));
    if (r.problem?.code === "pii-blocked") setBlocking(true);
  }

  if (done) {
    return (
      <div className="space-y-4" data-testid="interview-accepted">
        <Alert tone="success" title={t("submitted")}>
          {t("delay")}
        </Alert>
        <p className="text-sm text-muted">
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
      onSubmit={(e) => {
        e.preventDefault();
        if (busy) return;
        if (previewing) {
          if (terms && anon && !blocking) void submit();
          return;
        }
        if (!company) return setErrors({ company: t("pickCompany") });
        if (!stages.length) return setErrors({ stages: t("stagesNeeded") });
        setErrors({});
        setBlocking(true);
        setPreviewing(true);
      }}
    >
      <ProblemAlert problem={problem} shown={["company", "stages"]} />
      <fieldset disabled={previewing} className="min-w-0 space-y-6">
        <Field label={t("company")} required error={errors.company}>
          <EntityPicker
            kind="companies"
            locale={locale}
            value={company}
            onChange={setCompany}
            placeholder={t("pickCompany")}
          />
        </Field>
        <Field label={t("role")} optional>
          <EntityPicker
            kind="roles"
            locale={locale}
            value={role}
            onChange={setRole}
            placeholder={t("rolePlaceholder")}
          />
        </Field>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">{t("stages")}</legend>
          {errors.stages ? (
            <p role="alert" className="text-sm text-danger-fg">
              {errors.stages}
            </p>
          ) : null}
          <div className="grid gap-2 sm:grid-cols-3">
            {STAGES.map((s) => (
              <div
                key={s}
                className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 has-[[data-state=checked]]:border-brand"
              >
                <Checkbox
                  id={`st-${s}`}
                  checked={stages.includes(s)}
                  onCheckedChange={(on) => setStages(on === true ? [...stages, s] : stages.filter((x) => x !== s))}
                />
                <Label htmlFor={`st-${s}`}>{tco(`stage.${s}` as never)}</Label>
              </div>
            ))}
          </div>
        </fieldset>
        <Field label={t("duration")}>
          <Chips
            name="dur"
            label={t("duration")}
            value={duration}
            onChange={setDuration}
            options={DURATIONS.map((d) => ({ value: d, label: bandText(d, locale) }))}
          />
        </Field>
        <Field label={tco("difficulty")}>
          <Chips
            name="diff"
            label={tco("difficulty")}
            value={difficulty}
            onChange={setDifficulty}
            options={[1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: digits(n, locale) }))}
          />
        </Field>
        <Field label={t("outcome")}>
          <Chips
            name="out"
            label={t("outcome")}
            value={outcome}
            onChange={setOutcome}
            options={OUTCOMES.map((o) => ({ value: o, label: tco(`outcome.${o}` as never) }))}
          />
        </Field>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">{t("questions")}</legend>
          {questions.map((q, i) => (
            <Input
              key={i}
              aria-label={`${t("questions")} ${digits(i + 1, locale)}`}
              value={q}
              placeholder={t("questionExample")}
              maxLength={600}
              onChange={(e) => setQuestions(questions.map((x, j) => (j === i ? e.target.value : x)))}
            />
          ))}
          {questions.length < 10 ? (
            <Button type="button" size="sm" variant="ghost" onClick={() => setQuestions([...questions, ""])}>
              <Plus aria-hidden /> {t("addQuestion")}
            </Button>
          ) : null}
          <p className="text-xs text-muted">{t("noInterviewerNames")}</p>
        </fieldset>
        <Field label={t("salaryStage")} optional>
          <Chips
            name="sal"
            label={t("salaryStage")}
            value={salaryStage}
            onChange={setSalaryStage}
            options={[
              { value: "", label: t("omitAnswer") },
              ...STAGES.map((s) => ({ value: s, label: tco(`stage.${s}` as never) })),
            ]}
          />
        </Field>
        <Field label={t("experienceRating")} optional>
          <Chips
            name="exr"
            label={t("experienceRating")}
            value={rating}
            onChange={setRating}
            options={[
              { value: "", label: t("omitAnswer") },
              ...[1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: digits(n, locale) })),
            ]}
          />
        </Field>
        <Field label={t("description")} optional>
          <Textarea rows={4} maxLength={3000} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
      </fieldset>
      {previewing ? (
        <div className="space-y-4">
          <PiiPreview pros={description} questions={cleaned} onBlocking={setBlocking} disabled={busy} />
          <fieldset className="space-y-2" disabled={busy}>
            <div className="flex items-start gap-2">
              <Checkbox id="i-terms" checked={terms} onCheckedChange={(v) => setTerms(v === true)} />
              <Label htmlFor="i-terms">{t("consentTerms")}</Label>
            </div>
            <div className="flex items-start gap-2">
              <Checkbox id="i-anon" checked={anon} onCheckedChange={(v) => setAnon(v === true)} />
              <Label htmlFor="i-anon">{t("consentAnon")}</Label>
            </div>
          </fieldset>
        </div>
      ) : null}
      <div className="flex justify-end gap-3">
        {previewing ? (
          <Button
            type="button"
            variant="ghost"
            disabled={busy}
            onClick={() => {
              setPreviewing(false);
              setBlocking(true);
              setTerms(false);
              setAnon(false);
            }}
          >
            <ArrowLeft aria-hidden className="rtl:rotate-180" /> {tc("back")}
          </Button>
        ) : null}
        <Button type="submit" loading={busy} disabled={previewing && (!terms || !anon || blocking)}>
          {previewing ? <Send aria-hidden /> : <ShieldCheck aria-hidden />} {previewing ? tc("submit") : t("preview")}
        </Button>
      </div>
    </form>
  );
}
