import type { MetadataRoute } from "next";
import { call } from "@/lib/api";
import { env } from "@/lib/env";
import { locationSegment } from "@/lib/format";
import type { Company, Page, Role } from "@/lib/types";

export const revalidate = 3600;

const STATIC = [
  "",
  "/salaries",
  "/salaries/remote",
  "/companies",
  "/calculator",
  "/calculator/real-value",
  "/calculator/fx",
  "/methodology",
  "/guidelines",
  "/transparency",
  "/legal/takedown",
];

/** Pages with data only: a role page is listed for the places that have a publishable cell, a company when it is active. Nothing generated for empty cells. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const base = env().APP_URL.replace(/\/$/, "");
  const entry = (
    path: string,
    changeFrequency: "daily" | "weekly" | "monthly",
    priority: number,
  ): MetadataRoute.Sitemap[number] => ({
    url: `${base}${path || "/"}`,
    changeFrequency,
    priority,
    alternates: { languages: { fa: `${base}${path || "/"}`, en: `${base}/en${path}` } },
  });
  const out: MetadataRoute.Sitemap = STATIC.map((p) => entry(p, p === "" ? "daily" : "weekly", p === "" ? 1 : 0.7));
  const roles = (await call<{ items: Role[] }>("/v1/roles", { revalidate: 3600 })).data?.items ?? [];
  for (const role of roles.filter((r) => r.has_data)) {
    out.push(entry(`/salaries/${role.slug}`, "weekly", 0.9));
    const coverage = await call<{ items: { location: string; level: string }[] }>(
      `/v1/salaries/coverage?role=${role.slug}`,
      { revalidate: 3600 },
    );
    const seen = new Set<string>();
    for (const item of coverage.data?.items ?? []) {
      const segment = locationSegment(item.location);
      if (segment && !seen.has(segment) && item.level !== "country") {
        seen.add(segment);
        out.push(entry(`/salaries/${role.slug}/${segment}`, "weekly", 0.8));
      }
    }
  }
  let cursor: string | null = null;
  for (let i = 0; i < 20; i++) {
    const page: Page<Company> | null = (
      await call<Page<Company>>(`/v1/companies?limit=100${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`, {
        revalidate: 3600,
      })
    ).data;
    if (!page) break;
    for (const c of page.items) {
      out.push(
        entry(`/companies/${c.slug}`, "weekly", 0.8),
        entry(`/companies/${c.slug}/reviews`, "daily", 0.6),
        entry(`/companies/${c.slug}/interviews`, "weekly", 0.5),
      );
    }
    cursor = page.next_cursor;
    if (!cursor) break;
  }
  return out;
}
