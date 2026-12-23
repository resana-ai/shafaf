"use client";

import { BriefcaseBusiness, FileChartColumn, MapPin, ScanSearch } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Checkbox } from "@resana/ui/checkbox";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Label } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { useRouter } from "@/i18n/navigation";
import { useRef, useState } from "react";
import { Chips, ProblemAlert } from "@/components/forms/ui";
import { type ApiProblem, bff, newKey } from "@/lib/client";
import { digits } from "@/lib/format";

interface Cell {
  role: { slug: string; title_fa: string; title_en: string };
  location: string;
  experience_band: string;
  status: "number" | "fallback" | "empty";
  level?: string;
}
interface Coverage {
  data_version: string;
  summary: { total: number; numbers: number; fallbacks: number; empty: number };
  cells: Cell[];
}

/** Free coverage preview first (which cells have a number), then the order: nobody buys an empty report. */
export function BenchmarkOrder({
  roles,
  locations,
  locale,
}: {
  roles: { slug: string; title_fa: string; title_en: string }[];
  locations: { id: string; name_fa: string; name_en: string }[];
  locale: "fa" | "en";
}) {
  const t = useTranslations("employer");
  const tc = useTranslations("common");
  const router = useRouter();
  const [picked, setPicked] = useState<string[]>([]);
  const [places, setPlaces] = useState<string[]>(["city:tehran"]);
  const [basis, setBasis] = useState<"real" | "nominal">("real");
  const [coverage, setCoverage] = useState<Coverage | null>(null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newKey());
  const selection = useRef(0);
  function changed() {
    selection.current += 1;
    setCoverage(null);
    setProblem(null);
    key.current = newKey();
  }
  const spec = { roles: picked, locations: places, experience_bands: ["all"], basis, pay: "net", currency: "IRR" };
  const toggle = (list: string[], value: string, on: boolean) =>
    on ? [...new Set([...list, value])] : list.filter((x) => x !== value);

  const placeName = (id: string) => {
    const l = locations.find((x) => x.id === id);
    return l ? (locale === "fa" ? l.name_fa : l.name_en) : id;
  };

  async function preview() {
    const revision = selection.current;
    setBusy(true);
    setProblem(null);
    setCoverage(null);
    const r = await bff<Coverage>("employer/benchmark-reports/coverage", { body: spec });
    setBusy(false);
    if (selection.current !== revision) return;
    if (r.ok && r.data) setCoverage(r.data);
    else setProblem(r.problem);
  }
  async function order() {
    if (busy || !coverage) return;
    setBusy(true);
    setProblem(null);
    const r = await bff<{ id: string }>("employer/benchmark-reports", {
      body: spec,
      idempotencyKey: key.current,
      headers: { "If-Match": `"${coverage.data_version}"` },
    });
    setBusy(false);
    if (r.ok && r.data) router.push(`/employer/benchmarks/${r.data.id}`);
    else {
      if (r.status === 412) changed();
      setProblem(r.problem);
    }
  }
  return (
    <div className="space-y-6">
      <ProblemAlert problem={problem} />
      <fieldset className="space-y-2">
        <legend className="flex items-center gap-2 font-semibold">
          <BriefcaseBusiness aria-hidden className="size-4" />
          {t("roles")}
        </legend>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {roles.map((r) => (
            <div
              key={r.slug}
              className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 has-[[data-state=checked]]:border-brand"
            >
              <Checkbox
                id={`r-${r.slug}`}
                checked={picked.includes(r.slug)}
                disabled={busy}
                onCheckedChange={(on) => {
                  changed();
                  setPicked(toggle(picked, r.slug, on === true));
                }}
              />
              <Label htmlFor={`r-${r.slug}`}>{locale === "fa" ? r.title_fa : r.title_en}</Label>
            </div>
          ))}
        </div>
      </fieldset>
      <fieldset className="space-y-2">
        <legend className="flex items-center gap-2 font-semibold">
          <MapPin aria-hidden className="size-4" />
          {t("locations")}
        </legend>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {locations.map((l) => (
            <div
              key={l.id}
              className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 has-[[data-state=checked]]:border-brand"
            >
              <Checkbox
                id={`l-${l.id}`}
                checked={places.includes(l.id)}
                disabled={busy}
                onCheckedChange={(on) => {
                  changed();
                  setPlaces(toggle(places, l.id, on === true));
                }}
              />
              <Label htmlFor={`l-${l.id}`}>{locale === "fa" ? l.name_fa : l.name_en}</Label>
            </div>
          ))}
        </div>
      </fieldset>
      <fieldset disabled={busy}>
        <Chips
          name="bbasis"
          label={t("basis")}
          value={basis}
          onChange={(value) => {
            changed();
            setBasis(value);
          }}
          options={[
            { value: "real", label: t("real") },
            { value: "nominal", label: t("nominal") },
          ]}
        />
      </fieldset>
      <div className="flex flex-wrap gap-3">
        <Button
          type="button"
          variant="secondary"
          loading={busy}
          disabled={!picked.length || !places.length}
          onClick={() => void preview()}
          data-testid="coverage"
        >
          <ScanSearch aria-hidden /> {t("coverage")}
        </Button>
        <Button type="button" loading={busy} disabled={!coverage} onClick={() => void order()} data-testid="order">
          <FileChartColumn aria-hidden /> {t("order")}
        </Button>
      </div>
      <p className="text-sm text-muted">{t("coverageNote")}</p>
      {coverage ? (
        <section aria-live="polite" className="space-y-3" data-testid="coverage-result">
          <p className="flex flex-wrap items-center gap-3 text-sm">
            <Badge tone="success">
              {t("numbers")}: {digits(coverage.summary.numbers, locale)}
            </Badge>
            <Badge tone="info">
              {t("fallbacks")}: {digits(coverage.summary.fallbacks, locale)}
            </Badge>
            <Badge>
              {t("empty")}: {digits(coverage.summary.empty, locale)}
            </Badge>
            <span className="text-muted">
              {t("dataVersion")}: <span className="num-latin">{coverage.data_version}</span>
            </span>
          </p>
          <Table aria-label={t("coverage")}>
            <THead>
              <TR>
                <TH scope="col">{t("role")}</TH>
                <TH scope="col">{t("location")}</TH>
                <TH scope="col">{tc("status")}</TH>
              </TR>
            </THead>
            <TBody>
              {coverage.cells.map((c, i) => (
                <TR key={i}>
                  <TD>{locale === "fa" ? c.role.title_fa : c.role.title_en}</TD>
                  <TD>{placeName(c.location)}</TD>
                  <TD>
                    {c.status === "number"
                      ? t("numbers")
                      : c.status === "fallback"
                        ? `${t("fallbacks")} (${c.level})`
                        : t("empty")}
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
          <Alert tone="info">{t("priceNote")}</Alert>
        </section>
      ) : null}
    </div>
  );
}
