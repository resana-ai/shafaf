"use client";

import { Crown, MapPin, PenLine, Save, Trash2, UserPlus, UserRound } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Checkbox } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { Switch } from "@resana/ui/switch";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Chips, ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff } from "@/lib/client";
import { bandText } from "@/lib/format";

export function OrgSettingsForm({
  initial,
}: {
  initial: {
    notify_new_review: "instant" | "daily" | "off";
    weekly_digest: boolean;
    response_signature: string | null;
  };
}) {
  const t = useTranslations("employer");
  const tc = useTranslations("common");
  const [s, setS] = useState(initial);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [saved, setSaved] = useState<typeof initial | null>(null);
  const [pending, setPending] = useState(false);
  return (
    <form
      className="max-w-lg space-y-5"
      noValidate
      onSubmit={async (e) => {
        e.preventDefault();
        if (pending) return;
        setProblem(null);
        setPending(true);
        setSaved(null);
        const r = await bff("employer/settings", {
          method: "PATCH",
          body: {
            notify_new_review: s.notify_new_review,
            weekly_digest: s.weekly_digest,
            response_signature: s.response_signature || null,
          },
        });
        setPending(false);
        if (r.ok) setSaved(s);
        else setProblem(r.problem);
      }}
    >
      <ProblemAlert problem={problem} />
      <Field label={t("notifyNew")}>
        <Chips
          name="nnr"
          label={t("notifyNew")}
          value={s.notify_new_review}
          onChange={(v) => setS({ ...s, notify_new_review: v })}
          options={[
            { value: "instant", label: t("instant") },
            { value: "daily", label: t("daily") },
            { value: "off", label: tc("no") },
          ]}
        />
      </Field>
      <div className="flex items-center gap-3">
        <Switch id="wd" checked={s.weekly_digest} onCheckedChange={(on) => setS({ ...s, weekly_digest: on })} />
        <label htmlFor="wd" className="text-sm">
          {t("weeklyDigest")}
        </label>
      </div>
      <Field label={t("signatureDefault")} optional>
        <Input
          value={s.response_signature ?? ""}
          maxLength={120}
          onChange={(e) => setS({ ...s, response_signature: e.target.value })}
        />
      </Field>
      <div className="flex items-center gap-3">
        <Button type="submit" loading={pending}>
          <Save aria-hidden /> {tc("save")}
        </Button>
        {saved === s ? (
          <span role="status" className="text-sm text-success-fg">
            {tc("saved")}
          </span>
        ) : null}
      </div>
    </form>
  );
}

export function CompanyInfoForm({
  companyId,
  version,
  initial,
  coreLinked,
  locale,
  cityOptions,
}: {
  companyId: string;
  version: number;
  initial: { size_band: string | null; cities: string[]; website_domain: string | null };
  coreLinked: boolean;
  locale: "fa" | "en";
  cityOptions: { value: string; label: string }[];
}) {
  const t = useTranslations("employer");
  const tc = useTranslations("common");
  const router = useRouter();
  const [size, setSize] = useState(initial.size_band ?? "");
  const [cities, setCities] = useState(initial.cities);
  const [site, setSite] = useState(initial.website_domain ? `https://${initial.website_domain}` : "");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [saved, setSaved] = useState<{ site: string; size: string; cities: string[] } | null>(null);
  const [pending, setPending] = useState(false);
  const unchanged = saved?.site === site && saved.size === size && saved.cities === cities;
  if (coreLinked) return <p className="rounded-md bg-surface-2 p-3 text-sm">{t("core")}</p>;
  return (
    <form
      className="max-w-lg space-y-4"
      noValidate
      onSubmit={async (e) => {
        e.preventDefault();
        if (pending) return;
        setProblem(null);
        setPending(true);
        setSaved(null);
        const r = await bff(`employer/companies/${companyId}`, {
          method: "PATCH",
          headers: { "If-Match": `"${version}"` },
          body: { website: site || null, size_band: size || null, cities },
        });
        setPending(false);
        if (r.ok) {
          setSaved({ site, size, cities });
          router.refresh();
        } else setProblem(r.problem);
      }}
    >
      <ProblemAlert problem={problem} />
      <Field label={t("website")} optional>
        <Input dir="ltr" placeholder="https://company.ir" value={site} onChange={(e) => setSite(e.target.value)} />
      </Field>
      <Field label={t("size")}>
        <NativeSelect value={size} onChange={(e) => setSize(e.target.value)}>
          <option value="">{t("sizeUnknown")}</option>
          {["1-9", "10-19", "20-49", "50-199", "200-999", "1000+"].map((b) => (
            <option key={b} value={b}>
              {bandText(b, locale)}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <fieldset className="space-y-2">
        <legend className="flex items-center gap-1.5 text-sm font-medium">
          <MapPin aria-hidden className="size-4 opacity-60" />
          {t("cities")}
        </legend>
        <p className="text-xs text-muted">{t("citiesHint")}</p>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {[
            ...cityOptions,
            ...cities.filter((c) => !cityOptions.some((o) => o.value === c)).map((c) => ({ value: c, label: c })),
          ].map((o) => (
            <label
              key={o.value}
              className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 text-sm has-[[data-state=checked]]:border-brand"
            >
              <Checkbox
                checked={cities.includes(o.value)}
                disabled={!cities.includes(o.value) && cities.length >= 20}
                onCheckedChange={(on) =>
                  setCities(on === true ? [...cities, o.value] : cities.filter((c) => c !== o.value))
                }
              />
              {o.label}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="flex items-center gap-3">
        <Button type="submit" loading={pending}>
          <Save aria-hidden /> {tc("save")}
        </Button>
        {unchanged ? (
          <span role="status" className="text-sm text-success-fg">
            {tc("saved")}
          </span>
        ) : null}
      </div>
    </form>
  );
}

export function MembersManager({
  companyId,
  members,
  candidates,
  self,
}: {
  companyId: string;
  candidates: { user_id: string; name: string | null }[];
  members: { user_id: string; name: string | null; role: "owner" | "editor"; verification_method: string | null }[];
  self: string;
}) {
  const t = useTranslations("employer");
  const tc = useTranslations("common");
  const router = useRouter();
  const [userId, setUserId] = useState("");
  const [role, setRole] = useState<"owner" | "editor">("editor");
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  async function put(id: string, r: string) {
    setProblem(null);
    const res = await bff(`employer/companies/${companyId}/members/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: { role: r },
    });
    if (res.ok) {
      setUserId("");
      router.refresh();
    } else setProblem(res.problem);
  }
  async function del(id: string) {
    setProblem(null);
    const res = await bff(`employer/companies/${companyId}/members/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (res.ok) router.refresh();
    else setProblem(res.problem);
  }
  return (
    <div className="space-y-4">
      <ProblemAlert problem={problem} />
      <Table aria-label={t("members")}>
        <THead>
          <TR>
            <TH scope="col">{t("member")}</TH>
            <TH scope="col">{t("role")}</TH>
            <TH scope="col">
              <span className="sr-only">{tc("actions")}</span>
            </TH>
          </TR>
        </THead>
        <TBody>
          {members.map((m) => (
            <TR key={m.user_id}>
              <TD>
                <span className="inline-flex items-center gap-2">
                  <UserRound aria-hidden className="size-4" />
                  {m.name ?? t("unknownMember")}
                </span>
                {m.user_id === self ? ` (${t("you")})` : ""}
              </TD>
              <TD>{t(m.role)}</TD>
              <TD className="space-x-2 text-end">
                {m.user_id !== self ? (
                  <>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => void put(m.user_id, m.role === "owner" ? "editor" : "owner")}
                    >
                      {m.role === "owner" ? <PenLine aria-hidden /> : <Crown aria-hidden />}{" "}
                      {m.role === "owner" ? t("makeEditor") : t("makeOwner")}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => void del(m.user_id)}>
                      <Trash2 aria-hidden /> {tc("delete")}
                    </Button>
                  </>
                ) : null}
              </TD>
            </TR>
          ))}
        </TBody>
      </Table>
      {candidates.length ? (
        <form
          className="flex flex-wrap items-end gap-3"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void put(userId.trim(), role);
          }}
        >
          <Field label={t("addMember")} hint={t("addMemberHint")}>
            <NativeSelect value={userId} onChange={(e) => setUserId(e.target.value)}>
              <option value="">{t("pickMember")}</option>
              {candidates.map((c) => (
                <option key={c.user_id} value={c.user_id}>
                  {c.name ?? t("unknownMember")}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Chips
            name="mrole"
            label={t("role")}
            value={role}
            onChange={setRole}
            options={[
              { value: "editor", label: t("editor") },
              { value: "owner", label: t("owner") },
            ]}
          />
          <Button type="submit" disabled={!userId.trim()}>
            <UserPlus aria-hidden /> {t("addMember")}
          </Button>
        </form>
      ) : (
        <p className="flex items-center gap-2 text-sm text-muted">
          <UserPlus aria-hidden className="size-4" />
          {t("noOneToAdd")}
        </p>
      )}
    </div>
  );
}
