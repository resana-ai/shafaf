import { ProductFigure } from "@/components/product-figure";
import { Alert } from "@resana/ui/alert";
import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { BenchmarkOrder } from "@/components/employer/benchmark-order";
import { loadDirectory, loadLocations } from "@/lib/data";
import { requireSession } from "@/lib/session";

export default async function NewBenchmark({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const lang = locale === "en" ? "en" : "fa";
  const t = await getTranslations("employer");
  const session = await requireSession();
  if (!session.org)
    return (
      <Alert tone="warning" role="status">
        {t("noOrg")}
      </Alert>
    );
  const roles = (await loadDirectory()).filter((r) => r.has_data);
  const locations = (await loadLocations()).filter(
    (l) =>
      l.id.startsWith("city:") || l.id.startsWith("province:") || l.id === "country:ir" || l.id.startsWith("remote"),
  );
  return (
    <div className="space-y-6">
      <div className="workspace-intro section-intro">
        <PageHeader title={t("newReport")} description={t("benchmarksLead")} />
        <ProductFigure panel links={["/employer", "/employer/benchmarks"]} />
      </div>
      <BenchmarkOrder roles={roles} locations={locations} locale={lang} />
    </div>
  );
}
