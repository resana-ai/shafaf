"use client";

import { Send } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { ProblemAlert } from "@/components/forms/ui";
import { currentLoginUrl } from "@/components/sign-in-here";
import { type ApiProblem, bff, fieldErrors, newKey } from "@/lib/client";

/** A missing company is suggested for a moderator; reviews written for it wait until it exists. */
export function SuggestCompany({ initialName }: { initialName: string }) {
  const t = useTranslations("company");
  const tc = useTranslations("common");
  const [name, setName] = useState(initialName);
  const [english, setEnglish] = useState("");
  const [city, setCity] = useState("");
  const [site, setSite] = useState("");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const key = useRef(newKey());
  if (done)
    return (
      <Alert tone="success" role="status">
        {t("suggested")}
      </Alert>
    );
  return (
    <form
      className="max-w-lg space-y-3"
      noValidate
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        setProblem(null);
        setErrors({});
        const r = await bff("company-suggestions", {
          body: { name_fa: name, name_en: english || null, city: city || null, website: site || null },
          idempotencyKey: key.current,
        });
        setBusy(false);
        if (r.status === 401) return window.location.assign(currentLoginUrl());
        if (r.ok) setDone(true);
        else {
          setProblem(r.problem);
          setErrors(fieldErrors(r.problem));
        }
      }}
    >
      <SectionTitle as="h3" className="font-semibold">
        {t("suggest")}
      </SectionTitle>
      <ProblemAlert problem={problem && !Object.keys(errors).length ? problem : null} />
      <Field label={t("nameFa")} required error={errors.name_fa}>
        <Input value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Field label={t("nameEn")} optional>
        <Input dir="ltr" value={english} onChange={(e) => setEnglish(e.target.value)} />
      </Field>
      <Field label={t("city")} optional>
        <Input value={city} onChange={(e) => setCity(e.target.value)} />
      </Field>
      <Field label={t("website")} optional>
        <Input dir="ltr" value={site} onChange={(e) => setSite(e.target.value)} />
      </Field>
      <Button type="submit" loading={busy}>
        <Send aria-hidden /> {tc("submit")}
      </Button>
    </form>
  );
}
