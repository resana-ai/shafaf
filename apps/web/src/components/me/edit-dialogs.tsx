"use client";

import { Plus, Save } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";
import { BenefitPicker, type Benefits } from "@/components/forms/pay-parts";
import { Chips, ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff, fieldErrors } from "@/lib/client";
import { salaryAmount } from "@/lib/amount";
import { RATING_KEYS, digits, money, payInput } from "@/lib/format";
import type { OwnItem } from "@/lib/types";

interface Props {
  item: OwnItem;
  locale: "fa" | "en";
  onClose: () => void;
  onCloseAutoFocus: (event: Event) => void;
}

function EditDialog({
  title,
  note,
  busy,
  blocked = false,
  onClose,
  onCloseAutoFocus,
  onSave,
  saveLabel,
  children,
}: {
  title: string;
  note: string;
  busy: boolean;
  blocked?: boolean;
  onClose: () => void;
  onCloseAutoFocus: (event: Event) => void;
  onSave: () => void;
  saveLabel: string;
  children: ReactNode;
}) {
  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto" onCloseAutoFocus={onCloseAutoFocus}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{note}</DialogDescription>
        </DialogHeader>
        <form
          className="space-y-5"
          onSubmit={(event) => {
            event.preventDefault();
            if (!busy && !blocked) onSave();
          }}
        >
          <fieldset className="min-w-0 space-y-5" disabled={busy}>
            {children}
          </fieldset>
          <DialogFooter>
            <Button type="submit" disabled={blocked} loading={busy}>
              <Save aria-hidden /> {saveLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Keep one control per question so that embedded newlines survive an edit. */
export function EditInterview({ item, locale, onClose, onCloseAutoFocus }: Props) {
  const t = useTranslations("me");
  const tf = useTranslations("form");
  const tc = useTranslations("common");
  const company = useTranslations("company");
  const router = useRouter();
  const [description, setDescription] = useState(item.description ?? "");
  const [questions, setQuestions] = useState(item.questions?.length ? item.questions : [""]);
  const [difficulty, setDifficulty] = useState(String(item.difficulty ?? ""));
  const [rating, setRating] = useState(String(item.experience_rating ?? ""));
  const [busy, setBusy] = useState(false);
  const [invalid, setInvalid] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const stale = problem?.status === 412;
  const options = [1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: digits(n, locale) }));
  const tooShort = (q: string) => !!q.trim() && [...q.trim()].length < 5;
  const entered = questions.filter((q) => q.trim());
  const changes = {
    ...(description !== (item.description ?? "") ? { description } : {}),
    ...(Number(difficulty) !== item.difficulty ? { difficulty: Number(difficulty) } : {}),
    ...(rating && Number(rating) !== item.experience_rating ? { experience_rating: Number(rating) } : {}),
    ...(JSON.stringify(entered) !== JSON.stringify(item.questions ?? []) ? { questions: entered } : {}),
  };

  async function save() {
    setInvalid(true);
    if (questions.some(tooShort) || !item.version || !item.can_edit) return;
    setProblem(null);
    setBusy(true);
    const r = await bff(`interviews/${item.id}`, {
      method: "PATCH",
      headers: { "If-Match": `"${item.version}"` },
      body: changes,
    });
    setBusy(false);
    if (r.ok) {
      onClose();
      router.refresh();
    } else {
      setProblem({ ...r.problem, status: r.status });
      // Refresh the underlying list without replacing the draft in this dialog.
      if (r.status === 412) router.refresh();
    }
  }

  return (
    <EditDialog
      title={t("editInterview")}
      note={t("editInterviewNote")}
      busy={busy}
      blocked={stale || !Object.keys(changes).length}
      onClose={onClose}
      onCloseAutoFocus={onCloseAutoFocus}
      onSave={() => void save()}
      saveLabel={tc("save")}
    >
      {stale ? (
        <Alert tone="warning" role="alert">
          {t("changedInterview")}
        </Alert>
      ) : (
        <ProblemAlert problem={problem} />
      )}
      <Field label={company("difficulty")}>
        <Chips
          name="edit-difficulty"
          label={company("difficulty")}
          value={difficulty}
          onChange={setDifficulty}
          options={options}
        />
      </Field>
      <Field label={tf("experienceRating")} optional>
        <Chips
          name="edit-experience"
          label={tf("experienceRating")}
          value={rating}
          onChange={setRating}
          options={item.experience_rating ? options : [{ value: "", label: tf("omitAnswer") }, ...options]}
        />
      </Field>
      <fieldset className="min-w-0 space-y-2">
        <legend className="text-sm font-medium">{tf("questions")}</legend>
        {questions.map((question, i) => (
          <div key={i}>
            <Textarea
              dir="auto"
              rows={2}
              value={question}
              maxLength={600}
              aria-label={`${tf("questions")} ${digits(i + 1, locale)}`}
              aria-invalid={invalid && tooShort(question)}
              onChange={(e) => setQuestions(questions.map((q, n) => (i === n ? e.target.value : q)))}
            />
            {invalid && tooShort(question) ? (
              <p role="alert" className="text-sm text-danger-fg">
                {tf("minChars", { n: digits(5, locale) })}
              </p>
            ) : null}
          </div>
        ))}
        {questions.length < 10 ? (
          <Button type="button" size="sm" variant="ghost" onClick={() => setQuestions([...questions, ""])}>
            <Plus aria-hidden /> {tf("addQuestion")}
          </Button>
        ) : null}
      </fieldset>
      <Field label={tf("description")} optional>
        <Textarea
          dir="auto"
          rows={4}
          maxLength={3000}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </Field>
    </EditDialog>
  );
}

/** Change the amount, bonus, benefits and regularity of an own salary, in the period and unit it was entered in. */
export function EditSalary({ item, locale, onClose, onCloseAutoFocus }: Props) {
  const t = useTranslations("me");
  const tf = useTranslations("form");
  const tc = useTranslations("common");
  const router = useRouter();
  const [net, setNet] = useState("");
  const [gross, setGross] = useState("");
  const [bonus, setBonus] = useState("");
  const [benefits, setBenefits] = useState<Benefits>(item.benefits ?? {});
  const [delay, setDelay] = useState<"" | "never" | "sometimes" | "often">(item.pay_delay ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const currency = (item.base_net ?? item.base_gross)?.currency ?? "IRR";
  const entered =
    currency === "USD" ? "usd" : currency === "EUR" ? "eur" : item.entered_unit === "rial" ? "rial" : "toman";
  const unit = currency === "IRR" ? tf(entered === "rial" ? "rial" : "toman") : currency;
  const unclear = problem?.code === "unit-confirmation-required";

  function changeAmount(set: (value: string) => void, value: string) {
    set(value);
    if (unclear) setProblem(null);
  }

  async function save(confirmed = false) {
    const amounts = { base_net: net, base_gross: gross, bonus_annual: bonus };
    const given: Record<string, { amount: number; currency: string }> = {};
    const invalid: Record<string, string> = {};
    for (const [name, value] of Object.entries(amounts)) {
      if (!value.trim()) continue;
      const amount = salaryAmount(value, entered);
      if (amount === null) invalid[name] = t("badAmount");
      else given[name] = { amount, currency };
    }
    setErrors(invalid);
    if (Object.keys(invalid).length) return;
    setBusy(true);
    setProblem(null);
    const body = {
      ...given,
      benefits: Object.fromEntries(Object.entries(benefits).filter(([, on]) => on)),
      ...(delay ? { pay_delay: delay } : {}),
      unit_confirmed: confirmed,
    };
    const r = await bff(`me/contributions/${item.id}`, {
      method: "PATCH",
      body,
      headers: { "If-Match": `"${item.version}"` },
    });
    setBusy(false);
    if (r.ok) {
      onClose();
      router.refresh();
    } else {
      setProblem(r.problem);
      setErrors(fieldErrors(r.problem));
    }
  }
  const was = (value: OwnItem["base_net"], period: "monthly" | "annual" = "monthly") => {
    if (!value) return t("keepEmpty");
    const last =
      entered === "rial"
        ? `${new Intl.NumberFormat(locale).format(value.amount)} ${unit}`
        : money(value.amount, value.currency, locale);
    return `${tf(period)} · ${last} · ${t("keepEmpty")}`;
  };

  return (
    <EditDialog
      title={t("editSalary")}
      note={t("editSalaryNote")}
      busy={busy}
      onClose={onClose}
      onCloseAutoFocus={onCloseAutoFocus}
      onSave={() => void save()}
      saveLabel={tc("save")}
    >
      {unclear ? (
        <Alert tone="warning" role="alert" title={tf("unitQuestion")}>
          {problem?.detail ? <p>{problem.detail}</p> : null}
          <Button type="button" size="sm" className="mt-2" loading={busy} onClick={() => void save(true)}>
            {tf("unitIsRight")}
          </Button>
        </Alert>
      ) : (
        <ProblemAlert problem={problem} shown={["base_net", "base_gross", "bonus_annual"]} />
      )}
      <p className="text-sm text-muted">
        {t("enteredAs", { period: tf((item.entered_pay_period ?? "monthly") as never), unit })}
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("newNet")} hint={was(item.base_net)} error={errors.base_net}>
          <Input
            inputMode="decimal"
            className="num-latin"
            value={payInput(net, locale)}
            onChange={(e) => changeAmount(setNet, e.target.value)}
          />
        </Field>
        <Field label={t("newGross")} hint={was(item.base_gross)} error={errors.base_gross}>
          <Input
            inputMode="decimal"
            className="num-latin"
            value={payInput(gross, locale)}
            onChange={(e) => changeAmount(setGross, e.target.value)}
          />
        </Field>
      </div>
      <Field label={tf("bonus")} hint={was(item.bonus_annual, "annual")} error={errors.bonus_annual}>
        <Input
          inputMode="decimal"
          className="num-latin"
          value={payInput(bonus, locale)}
          onChange={(e) => changeAmount(setBonus, e.target.value)}
        />
      </Field>
      <BenefitPicker id="edit" value={benefits} onChange={setBenefits} />
      <Field label={tf("payDelay")}>
        <Chips
          name="edit-delay"
          label={tf("payDelay")}
          value={delay}
          onChange={setDelay}
          options={(["never", "sometimes", "often"] as const).map((value) => ({ value, label: tf(value) }))}
        />
      </Field>
    </EditDialog>
  );
}

/** Change the texts and the seven ratings of an own review; an edit that still waits is shown, not the older text. */
export function EditReview({ item, locale, onClose, onCloseAutoFocus }: Props) {
  const t = useTranslations("me");
  const tf = useTranslations("form");
  const tc = useTranslations("common");
  const tco = useTranslations("company");
  const tr = useTranslations("rating");
  const router = useRouter();
  const last = { ...item, ...item.waiting_edit };
  const [pros, setPros] = useState(last.pros ?? "");
  const [cons, setCons] = useState(last.cons ?? "");
  const [advice, setAdvice] = useState(last.advice ?? "");
  const [ratings, setRatings] = useState<Record<string, number>>(last.ratings ?? {});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const count = (text: string) => `${digits(text.length, locale)} / ${digits(3000, locale)}`;

  async function save() {
    const short = tf("minChars", { n: digits(30, locale) });
    const wrong: Record<string, string> = {
      ...(pros.trim().length < 30 ? { pros: short } : {}),
      ...(cons.trim().length < 30 ? { cons: short } : {}),
      ...(RATING_KEYS.every((k) => ratings[k]) ? {} : { ratings: tf("ratingsNeeded") }),
    };
    setErrors(wrong);
    if (Object.keys(wrong).length) return;
    setBusy(true);
    setProblem(null);
    const r = await bff(`reviews/${item.id}`, {
      method: "PATCH",
      body: { pros, cons, advice, ratings },
      headers: { "If-Match": `"${item.version}"` },
    });
    setBusy(false);
    if (r.ok) {
      onClose();
      router.refresh();
    } else {
      setProblem(r.problem);
      setErrors(fieldErrors(r.problem));
    }
  }

  return (
    <EditDialog
      title={t("edit")}
      note={t("editNote")}
      busy={busy}
      onClose={onClose}
      onCloseAutoFocus={onCloseAutoFocus}
      onSave={() => void save()}
      saveLabel={tc("save")}
    >
      <ProblemAlert problem={problem} shown={["pros", "cons", "advice", "ratings"]} />
      <fieldset className="space-y-3">
        <legend className="font-semibold">{tf("ratings")}</legend>
        {errors.ratings ? (
          <p role="alert" className="text-sm text-danger-fg">
            {errors.ratings}
          </p>
        ) : null}
        {RATING_KEYS.map((k) => (
          <div key={k} className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm">{tr(k)}</span>
            <Chips
              name={`edit-${k}`}
              label={tr(k)}
              value={ratings[k] ? String(ratings[k]) : ""}
              onChange={(v) => setRatings({ ...ratings, [k]: Number(v) })}
              options={[1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: digits(n, locale) }))}
            />
          </div>
        ))}
      </fieldset>
      <Field label={tco("pros")} required error={errors.pros} hint={count(pros)}>
        <Textarea rows={5} maxLength={3000} value={pros} onChange={(e) => setPros(e.target.value)} />
      </Field>
      <Field label={tco("cons")} required error={errors.cons} hint={count(cons)}>
        <Textarea rows={5} maxLength={3000} value={cons} onChange={(e) => setCons(e.target.value)} />
      </Field>
      <Field label={tco("advice")} optional error={errors.advice}>
        <Textarea rows={3} maxLength={3000} value={advice} onChange={(e) => setAdvice(e.target.value)} />
      </Field>
    </EditDialog>
  );
}
