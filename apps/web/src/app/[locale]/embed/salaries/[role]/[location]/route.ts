import { env } from "@/lib/env";
import { ApiError } from "@/lib/api";
import { loadLocations, loadRole } from "@/lib/data";
import { locationFromSegment, salaryPath } from "@/lib/format";
import { payCard } from "@/lib/pay-card";
import { loadSalary } from "@/lib/salary";
import type { SalaryCell } from "@/lib/types";

/** The pay card other websites show in a frame: public data only, the same for everyone, so it may be cached. */
export async function GET(
  request: Request,
  { params }: { params: Promise<{ locale: string; role: string; location: string }> },
) {
  const { locale: lang, role: slug, location } = await params;
  const locale = lang === "en" ? "en" : "fa";
  const asked = new URL(request.url).searchParams.get("theme");
  const unavailable = () => new Response("Unavailable", { status: 503, headers: { "Cache-Control": "no-store" } });
  // Lookup helpers throw on transport failures, before loadSalary can run.
  const metadata = await Promise.all([loadRole(slug), loadLocations()]).catch((error: unknown) => {
    if (error instanceof ApiError) return null;
    throw error;
  });
  if (!metadata) return unavailable();
  const [role, locations] = metadata;
  const id = locationFromSegment(
    location,
    locations.map((l) => l.id),
  );
  if (!locations.length) return unavailable(); // the list could not be read: that is no "not found"
  if (!role || !id) return new Response("Not found", { status: 404 });
  const data = await loadSalary({ role: role.slug, location: id, auth: false });
  if (data.status >= 400) return unavailable();
  const place = locations.find((l) => l.id === id);
  const html = payCard({
    cell: data.cell.status === "ok" ? (data.cell as SalaryCell) : null,
    title: locale === "fa" ? role.title_fa : role.title_en,
    place: (locale === "fa" ? place?.name_fa : place?.name_en) ?? "",
    link: new URL(`${locale === "en" ? "/en" : ""}${salaryPath(role.slug, id)}`, env().APP_URL).href,
    locale,
    theme: asked === "light" || asked === "auto" ? asked : "dark",
  });
  return new Response(html, {
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "public, max-age=300, stale-while-revalidate=3600",
      "Content-Security-Policy":
        "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors *; base-uri 'none'; form-action 'none'",
    },
  });
}
