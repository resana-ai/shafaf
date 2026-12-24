/** The response shapes the pages read (the API's OpenAPI document types the requests; these are what the screens show). */

export interface Range {
  min: number;
  max: number;
  currency: string;
}

export interface Role {
  id: string;
  slug: string;
  title_fa: string;
  title_en: string;
  family?: string;
  has_data?: boolean;
  aliases?: string[];
}

export interface SalaryCell {
  status: "ok" | "insufficient" | "locked" | string;
  cell_key: string;
  level: "city" | "province" | "country" | "remote" | string;
  fallback_from: string | null;
  series: "reported" | "advertised";
  role: Pick<Role, "id" | "slug" | "title_fa" | "title_en">;
  location: { id: string; name_fa: string; name_en: string };
  experience_band: string;
  basis: "real" | "nominal";
  pay: "net" | "gross";
  pay_period: string;
  currency: string;
  n_bucket: string | null;
  confidence: "low" | "medium" | "high" | null;
  cpi_base_month: string | null;
  data_version: string;
  published_at: string | null;
  url?: string;
  p50_range?: Range;
  percentiles?: Partial<Record<"p25" | "p50" | "p75", { amount: number; currency: string }>>;
  p25?: number | null;
  p50?: number | null;
  p75?: number | null;
  access: { level: "public" | "full"; unlock_until: string | null; daily_views_remaining?: number | null };
  by_experience?: { band: string; p50: number | null; n_bucket: string | null }[];
  by_city?: { location: string; name_fa: string; name_en: string; p50: number | null; n_bucket: string | null }[];
  unlock?: { reason: string; hint?: string };
}

export interface TrendPoint {
  year: number;
  season: number;
  p50: number | null;
  n_bucket?: string | null;
}

export interface Company {
  id: string;
  slug: string;
  name_fa: string;
  name_en: string | null;
  website_domain: string | null;
  industry: string | null;
  size_band: string | null;
  cities: string[];
  logo_url: string | null;
  claimed: boolean;
  ratings:
    | (Record<string, number | string | Record<string, number>> & {
        distribution?: Record<string, number>;
        review_count_bucket?: string;
      })
    | null;
  pay_timeliness: { band: string; reports_bucket: string } | null;
  interview_count_bucket: string | null;
  url: string;
}

export interface Review {
  id: string;
  company_id: string;
  employment_status: "current" | "former" | null;
  role_family: string | null;
  tenure_band: string | null;
  ratings: Record<string, number>;
  pros: string;
  cons: string;
  advice: string | null;
  verified: boolean;
  solicited: boolean;
  season: string;
  edited: boolean;
  helpful: string | null;
  response: {
    id: string;
    body?: string;
    text?: string;
    signature?: string | null;
    season?: string;
    edited?: boolean;
    hidden?: boolean;
    label_fa?: string;
    responded_to_older_version?: boolean;
  } | null;
  company?: { slug: string; name_fa: string };
}

export interface Interview {
  id: string;
  company?: { slug: string; name_fa: string };
  response?: Review["response"];
  verified?: boolean;
  helpful?: string | null;
  edited?: boolean;
  salary_discussed_at_stage?: string | null;
  experience_rating?: number | null;
  stages: string[];
  duration_band: string;
  difficulty: number;
  outcome: string;
  questions: string[];
  description: string | null;
  season: string;
  role_title?: string | null;
}

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}

export interface Methodology {
  data_version: string;
  cpi_base_month: string | null;
  latest_price_index_month: string | null;
  thresholds: Record<string, number>;
  rounding: string;
  publication: string;
  sources: Record<string, string>;
  taxonomy_version: string;
}

export interface Access {
  full: boolean;
  until: string | null;
  views_left: number | null;
  basis: string | null;
  first_job_available?: boolean;
}

export interface Contribution {
  id: string;
  kind: "salary" | "review" | "interview";
  status: string;
  reason?: string | null;
  summary: string;
  company?: string | null;
  created_season: string;
  editable_until: string | null;
  case_id?: string | null;
}

export interface Location {
  id: string;
  name_fa: string;
  name_en: string;
}

export interface MyAccess {
  level: "full" | "public";
  unlock_until: string | null;
  daily_views_remaining: number | null;
  first_job_available: boolean;
}

export interface Settings {
  language: "fa" | "en";
  display_basis: "real" | "nominal";
  display_pay: "net" | "gross";
  display_unit: "toman" | "rial";
  low_data_mode: "auto" | "on" | "off";
  notify: Record<string, string[]>;
}

export interface OwnItem {
  id: string;
  kind: "salary" | "review" | "interview";
  status: string;
  reason?: string | null;
  reason_code?: string | null;
  version?: number;
  season?: string;
  edit_until?: string;
  case_id?: string | null;
  can_appeal?: boolean;
  appeal_pending?: boolean;
  can_edit?: boolean;
  can_delete?: boolean;
  company_id?: string | null;
  pros?: string;
  cons?: string;
  advice?: string | null;
  ratings?: Record<string, number>;
  /** An edit of a published review that a moderator has not decided yet. */
  waiting_edit?: { pros?: string; cons?: string; advice?: string | null; ratings?: Record<string, number> } | null;
  location?: string;
  experience_band?: string;
  period?: string | null;
  base_net?: { amount: number; currency: string } | null;
  base_gross?: { amount: number; currency: string } | null;
  verification?: string;
  outcome?: string;
  difficulty?: number;
  experience_rating?: number | null;
  questions?: string[];
  description?: string | null;
  entered_pay_period?: "monthly" | "annual" | "hourly";
  entered_unit?: "toman" | "rial" | "usd";
  employment_type?: string;
  bonus_annual?: { amount: number; currency: string } | null;
  benefits?: Record<string, boolean | number>;
  pay_delay?: "never" | "sometimes" | "often" | null;
}

export interface MyContributions {
  access: { level: string; unlock_until: string | null; first_job_available: boolean };
  salaries: OwnItem[];
  reviews: OwnItem[];
  interviews: OwnItem[];
}
