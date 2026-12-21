import { SectionTitle } from "@resana/ui/section-title";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { PriceIndexForm, RollbackForm } from "@/components/console/ops-forms";
import { call, unwrap } from "@/lib/api";

export default async function ReferenceData({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("console");
  const [index, versions] = await Promise.all([
    call<{ items: { month: string; value: number; source: string; status: string; entered_by_me: boolean }[] }>(
      "/v1/ops/price-index",
      { auth: true },
    ),
    call<{ items: { version: string; status: string; cell_count: number; published_at: string; reason: string }[] }>(
      "/v1/ops/aggregates",
      { auth: true },
    ),
  ]);
  return (
    <div className="space-y-10">
      <section aria-labelledby="pi" className="space-y-3">
        <SectionTitle id="pi" className="text-xl font-bold">
          {t("priceIndex")}
        </SectionTitle>
        <p className="text-sm text-muted">{t("priceIndexNote")}</p>
        <PriceIndexForm rows={unwrap(index).items} />
      </section>
      <section aria-labelledby="rb" className="space-y-3">
        <SectionTitle id="rb" className="text-xl font-bold">
          {t("versions")}
        </SectionTitle>
        <RollbackForm versions={unwrap(versions).items} />
      </section>
    </div>
  );
}
