"use client";

import { ChartColumn, LayoutDashboard, MessageSquareReply, Settings2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";

export function EmployerTabs({ company, owner }: { company: string; owner: boolean }) {
  const t = useTranslations("employer");
  const pathname = usePathname();
  const base = `/employer/${company}`;
  const tabs = [
    { href: base, label: t("overview"), Icon: LayoutDashboard },
    { href: `${base}/reviews`, label: t("reviewQueue"), Icon: MessageSquareReply },
    { href: `${base}/stats`, label: t("stats"), Icon: ChartColumn },
    ...(owner ? [{ href: `${base}/settings`, label: t("settings"), Icon: Settings2 }] : []),
  ];
  return (
    <nav aria-label={t("title")} className="mb-6 flex gap-1 overflow-x-auto border-b border-border">
      {tabs.map((tab) => (
        <Link
          key={tab.href}
          href={tab.href as never}
          aria-current={pathname === tab.href ? "page" : undefined}
          className={`inline-flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${pathname === tab.href ? "border-brand text-fg" : "border-transparent text-muted hover:text-fg"}`}
        >
          <tab.Icon aria-hidden className="size-4 shrink-0" />
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
