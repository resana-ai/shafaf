import { getTranslations } from "next-intl/server";
import { AppLink } from "@/components/app-link";

export async function SiteFooter() {
  const t = await getTranslations("footer");
  return (
    <footer className="mt-12 border-t border-border/60 bg-surface/50">
      <div className="mx-auto grid max-w-6xl gap-6 px-4 py-8 text-sm sm:grid-cols-[1fr_auto]">
        <div className="space-y-1">
          <p className="font-semibold">{t("tagline")}</p>
          <p className="max-w-xl text-muted">{t("privacy")}</p>
          <p className="text-xs text-muted">{t("built")}</p>
        </div>
        <nav aria-label={t("legal")} className="flex flex-wrap gap-x-5 gap-y-2 sm:flex-col">
          <AppLink href="/methodology" className="hover:underline">
            {t("methodology")}
          </AppLink>
          <AppLink href="/guidelines" className="hover:underline">
            {t("guidelines")}
          </AppLink>
          <AppLink href="/transparency" className="hover:underline">
            {t("transparency")}
          </AppLink>
          <AppLink href="/legal/takedown" className="hover:underline">
            {t("takedown")}
          </AppLink>
        </nav>
      </div>
    </footer>
  );
}
