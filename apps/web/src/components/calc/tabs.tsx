"use client";

import { ArrowLeftRight, ReceiptText, TrendingUp } from "lucide-react";
import { useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";

export function CalcTabs() {
  const t = useTranslations("calc");
  const pathname = usePathname();
  const tabs = [
    { href: "/calculator", label: t("netGross"), Icon: ReceiptText },
    { href: "/calculator/real-value", label: t("realValue"), Icon: TrendingUp },
    { href: "/calculator/fx", label: t("fx"), Icon: ArrowLeftRight },
  ];
  return (
    <nav aria-label={t("title")} className="flex gap-1 overflow-x-auto border-b border-border print:hidden">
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
