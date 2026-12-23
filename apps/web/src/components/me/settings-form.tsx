"use client";

import { Bell, BellRing, FileCheck2, Hourglass, Mail, MessageSquareReply, Save } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Checkbox } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { Chips, ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff } from "@/lib/client";
import type { Settings } from "@/lib/types";

const NOTIFY_ICON = {
  contribution_status: <FileCheck2 aria-hidden className="size-4" />,
  employer_response: <MessageSquareReply aria-hidden className="size-4" />,
  access_expiry: <Hourglass aria-hidden className="size-4" />,
} as const;

export function SettingsForm({ initial }: { initial: Settings }) {
  const t = useTranslations("me");
  const tc = useTranslations("common");
  const [s, setS] = useState<Settings>(initial);
  const [state, setState] = useState<"idle" | "saved">("idle");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const change = (next: Partial<Settings>) => {
    setState("idle");
    setProblem(null);
    setS((current) => ({ ...current, ...next }));
  };
  const channel = (key: string, name: string, on: boolean) => {
    const current = new Set(s.notify[key] ?? []);
    if (on) current.add(name);
    else current.delete(name);
    change({ notify: { ...s.notify, [key]: [...current] } });
  };
  return (
    <form
      className="max-w-xl space-y-6"
      noValidate
      onSubmit={async (event) => {
        event.preventDefault();
        if (busy) return;
        setBusy(true);
        setProblem(null);
        setState("idle");
        const r = await bff("me/settings", { method: "PATCH", body: s });
        setBusy(false);
        if (r.ok) setState("saved");
        else setProblem(r.problem ?? { code: "network" });
      }}
    >
      <ProblemAlert problem={problem} />
      <fieldset className="min-w-0 space-y-6" disabled={busy}>
        <Field label={t("language")}>
          <Chips
            name="lang"
            label={t("language")}
            value={s.language}
            onChange={(v) => change({ language: v })}
            options={[
              { value: "fa", label: t("persian") },
              { value: "en", label: t("english") },
            ]}
          />
        </Field>
        <Field label={t("displayBasis")}>
          <Chips
            name="basis"
            label={t("displayBasis")}
            value={s.display_basis}
            onChange={(v) => change({ display_basis: v })}
            options={[
              { value: "real", label: t("real") },
              { value: "nominal", label: t("nominal") },
            ]}
          />
        </Field>
        <Field label={t("displayPay")}>
          <Chips
            name="pay"
            label={t("displayPay")}
            value={s.display_pay}
            onChange={(v) => change({ display_pay: v })}
            options={[
              { value: "net", label: t("net") },
              { value: "gross", label: t("gross") },
            ]}
          />
        </Field>
        <Field label={t("displayUnit")}>
          <Chips
            name="unit"
            label={t("displayUnit")}
            value={s.display_unit}
            onChange={(v) => change({ display_unit: v })}
            options={[
              { value: "toman", label: tc("toman") },
              { value: "rial", label: t("rial") },
            ]}
          />
        </Field>
        <Field label={t("lowData")}>
          <Chips
            name="low"
            label={t("lowData")}
            value={s.low_data_mode}
            onChange={(v) => change({ low_data_mode: v })}
            options={[
              { value: "auto", label: t("auto") },
              { value: "on", label: t("on") },
              { value: "off", label: t("off") },
            ]}
          />
        </Field>
        <fieldset className="space-y-3">
          <legend className="mb-1 flex items-center gap-2 font-medium">
            <BellRing aria-hidden className="size-4" />
            {t("notifications")}
          </legend>
          {(["contribution_status", "employer_response", "access_expiry"] as const).map((key) => (
            <div key={key} className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-2 text-sm">
                {NOTIFY_ICON[key]}
                {t(`notify.${key}`)}
              </span>
              <span className="flex gap-4 text-sm">
                {(["in_app", "email"] as const).map((name) => (
                  <label
                    key={name}
                    className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2"
                  >
                    <Checkbox
                      aria-label={t(`notify.${key}`) + " · " + t(`channel.${name}`)}
                      disabled={busy}
                      checked={(s.notify[key] ?? []).includes(name)}
                      onCheckedChange={(on) => channel(key, name, on === true)}
                    />
                    {name === "email" ? (
                      <Mail aria-hidden className="size-4" />
                    ) : (
                      <Bell aria-hidden className="size-4" />
                    )}
                    {t(`channel.${name}`)}
                  </label>
                ))}
              </span>
            </div>
          ))}
        </fieldset>
      </fieldset>
      <div className="flex items-center gap-3">
        <Button type="submit" loading={busy}>
          <Save aria-hidden /> {tc("save")}
        </Button>
        {state === "saved" ? (
          <span role="status" className="text-sm text-success-fg" data-testid="settings-saved">
            {tc("saved")}
          </span>
        ) : null}
      </div>
    </form>
  );
}
