import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { SettingsForm } from "@/components/me/settings-form";
import { call, unwrap } from "@/lib/api";
import type { Settings } from "@/lib/types";

export default async function SettingsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("me");
  const settings = unwrap(await call<Settings>("/v1/me/settings", { auth: true }));
  return (
    <div className="space-y-6">
      <PageHeader title={t("settings")} />
      <SettingsForm initial={settings} />
    </div>
  );
}
