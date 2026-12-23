"use client";

import { Alert } from "@resana/ui/alert";
import { useTranslations } from "next-intl";
import { type ApiProblem, fieldErrors } from "@/lib/client";

/**
 * A failed call, in words: the API's own title, the fields it refused and the trace id support asks for.
 * `shown` names the fields that print their own error, so that no refusal is ever left without a message.
 */
export function ProblemAlert({ problem, shown = [] }: { problem: ApiProblem | null; shown?: string[] }) {
  const t = useTranslations("common");
  if (!problem) return null;
  const refused = Object.entries(fieldErrors(problem));
  const rest = refused.filter(([field]) => !shown.includes(field));
  if (refused.length && !rest.length) return null;
  return (
    <Alert tone="danger" role="alert" className="my-3">
      <p>{problem.code === "network" ? t("failed") : (problem.title ?? t("failed"))}</p>
      {problem.detail ? <p className="mt-1 text-sm">{problem.detail}</p> : null}
      {rest.length ? (
        <ul className="mt-1 list-inside list-disc text-sm">
          {rest.map(([field, message]) => (
            <li key={field}>
              <span className="num-latin">{field}</span>: {message}
            </li>
          ))}
        </ul>
      ) : null}
      {problem.trace_id ? (
        <p className="mt-1 text-xs opacity-80">
          {t("traceId")}: <span className="num-latin">{problem.trace_id}</span>
        </p>
      ) : null}
    </Alert>
  );
}

export function Chips<T extends string>({
  name,
  value,
  onChange,
  options,
  label,
}: {
  name: string;
  value: T | "";
  onChange: (value: T) => void;
  options: { value: T; label: string }[];
  label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-wrap gap-2">
      {options.map((option) => (
        <label
          key={option.value}
          className={`cursor-pointer rounded-full border px-3 py-1.5 text-sm transition has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring ${
            value === option.value
              ? "border-brand bg-brand-soft text-brand-fg"
              : "border-border bg-surface hover:border-brand"
          }`}
        >
          <input
            type="radio"
            name={name}
            value={option.value}
            checked={value === option.value}
            onChange={() => onChange(option.value)}
            className="sr-only"
          />
          {option.label}
        </label>
      ))}
    </div>
  );
}
