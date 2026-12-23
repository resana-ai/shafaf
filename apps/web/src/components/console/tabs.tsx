"use client";

import { useTranslations } from "next-intl";
import { Building2, ChartNoAxesCombined, ClipboardCheck, FileWarning } from "lucide-react";
import { Link, usePathname } from "@/i18n/navigation";

export function ConsoleTabs({ canViewReference }: { canViewReference: boolean }) {
  const t = useTranslations("console");
  const pathname = usePathname();
  const tabs = [
    { href: "/console/moderation", label: t("cases"), Icon: ClipboardCheck },
    { href: "/console/takedowns", label: t("takedowns"), Icon: FileWarning },
    { href: "/console/companies", label: t("companies"), Icon: Building2 },
    ...(canViewReference
      ? [{ href: "/console/reference-data", label: t("reference"), Icon: ChartNoAxesCombined }]
      : []),
  ];
  return (
    <nav aria-label={t("title")} className="mb-6 flex gap-1 overflow-x-auto border-b border-border">
      {tabs.map((tab) => (
        <Link
          key={tab.href}
          href={tab.href as never}
          aria-current={pathname.startsWith(tab.href) ? "page" : undefined}
          className={`inline-flex min-h-11 shrink-0 items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${pathname.startsWith(tab.href) ? "border-brand text-fg" : "border-transparent text-muted hover:text-fg"}`}
        >
          <tab.Icon aria-hidden className="size-4" />
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
