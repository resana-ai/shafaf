import "server-only";
import { call, optional, unwrap } from "./api";
import type { Company, Location, Methodology, Page, Review, Role } from "./types";

/** Public reads: no cookie, cached, shared. Tags let a new data version or a published review refresh them. */
export const TAGS = {
  salaries: "salaries",
  companies: "companies",
  company: (slug: string) => `company:${slug}`,
  reviews: (slug: string) => `reviews:${slug}`,
} as const;

/** The salary directory is shared by both languages. An outage should give a retry, not "0 jobs". */
export async function loadDirectory(): Promise<Role[]> {
  const result = await call<{ items: Role[] }>("/v1/roles", { tags: [TAGS.salaries] });
  return unwrap(result).items;
}

export async function loadRoles(q: string, limit = 20): Promise<Role[]> {
  if (q.trim().length < 2) return [];
  const r = await call<{ items: Role[] }>(`/v1/roles?q=${encodeURIComponent(q)}&limit=${limit}`, {
    tags: [TAGS.salaries],
    revalidate: 600,
  });
  return unwrap(r).items;
}

export async function loadRole(slug: string): Promise<Role | null> {
  const r = await call<Role>(`/v1/roles/${encodeURIComponent(slug)}`, { tags: [TAGS.salaries], revalidate: 600 });
  return optional(r);
}

export async function loadLocations(): Promise<Location[]> {
  const r = await call<{ items: Location[] }>("/v1/locations", { revalidate: 3600 });
  return unwrap(r).items;
}

export async function loadMethodology(): Promise<Methodology> {
  return unwrap(await call<Methodology>("/v1/methodology", { tags: [TAGS.salaries], revalidate: 600 }));
}

export async function loadCompany(slug: string): Promise<Company | null> {
  return optional(await call<Company>(`/v1/companies/${encodeURIComponent(slug)}`, { tags: [TAGS.company(slug)] }));
}

export async function loadReviews(slug: string, query: string, auth = false): Promise<Page<Review>> {
  const r = await call<Page<Review>>(`/v1/companies/${encodeURIComponent(slug)}/reviews${query ? `?${query}` : ""}`, {
    tags: [TAGS.reviews(slug)],
    auth,
  });
  return unwrap(r);
}

export function personalised(auth: boolean) {
  return auth ? { auth: true as const } : {};
}
