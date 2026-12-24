import "server-only";
import { call } from "./api";
import { TAGS } from "./data";
import type { Access, SalaryCell, TrendPoint } from "./types";

export interface SalaryQuery {
  role: string;
  location: string;
  experience?: string;
  basis?: "real" | "nominal";
  pay?: "net" | "gross";
  auth: boolean;
}

export interface Trends {
  series: { real: TrendPoint[]; nominal: TrendPoint[] };
  cpi_base_month: string | null;
  annual_raise_months: number[];
  level: string;
  fallback_from: string | null;
}

export interface Distribution {
  bins: { from: number; to: number; share_percent: number }[];
  n_bucket: string | null;
  currency: string;
}

export interface Coverage {
  items: { location: string; level: string; experience_band: string; name_fa: string }[];
}

export interface SalaryData {
  cell:
    | SalaryCell
    | {
        status: "insufficient_data";
        advertised?: SalaryCell | null;
        invite?: string;
        access?: { level: "public" | "full" };
      };
  trends: Trends | null;
  distribution: Distribution | null;
  advertised: (SalaryCell & { label_fa?: string }) | { status: "insufficient_data" } | null;
  coverage: Coverage | null;
  locked: boolean;
  status: number;
}

function qs(query: SalaryQuery): string {
  const params = new URLSearchParams({ role: query.role, location: query.location });
  if (query.experience && query.experience !== "all") params.set("experience", query.experience);
  params.set("basis", query.basis ?? "real");
  params.set("pay", query.pay ?? "net");
  return params.toString();
}

/** Everything the salary page shows. Public reads carry no cookie and are cached; the private twin sends the token. */
export async function loadSalary(query: SalaryQuery): Promise<SalaryData> {
  const opts = query.auth ? { auth: true as const } : { tags: [TAGS.salaries] };
  const head = await call<SalaryData["cell"]>(`/v1/salaries?${qs(query)}`, opts);
  const advertised = await call<SalaryData["advertised"]>(
    `/v1/salaries/advertised?${new URLSearchParams({ role: query.role, location: query.location })}`,
    { tags: [TAGS.salaries] },
  );
  const coverage = await call<Coverage>(`/v1/salaries/coverage?role=${encodeURIComponent(query.role)}`, {
    tags: [TAGS.salaries],
  });
  const base: SalaryData = {
    cell: head.data ?? { status: "insufficient_data" },
    trends: null,
    distribution: null,
    advertised: advertised.data,
    coverage: coverage.data,
    locked: head.status === 403,
    status: head.status,
  };
  const cell = head.data as SalaryCell | null;
  if (query.auth && head.ok && cell?.status === "ok" && cell.access?.level === "full") {
    const tail = new URLSearchParams({ role: query.role, location: query.location, pay: query.pay ?? "net" });
    if (query.experience && query.experience !== "all") tail.set("experience", query.experience);
    const [trends, distribution] = await Promise.all([
      call<Trends>(`/v1/salaries/trends?${tail}`, { auth: true }),
      call<Distribution>(`/v1/salaries/distribution?${tail}&basis=${query.basis ?? "real"}`, { auth: true }),
    ]);
    base.trends = trends.data;
    base.distribution = distribution.data;
  }
  return base;
}

export async function loadAccess(): Promise<Access | null> {
  const r = await call<Access>("/v1/me/access", { auth: true });
  return r.data;
}
