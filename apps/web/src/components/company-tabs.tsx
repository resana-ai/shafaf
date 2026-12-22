"use client";

import { Banknote, LayoutDashboard, MessageSquareText, UsersRound } from "lucide-react";
import { useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";

/** Overview, reviews, interviews, salaries: plain links (they work without JavaScript), the current one marked. */
export function CompanyTabs({ slug }: { slug: string }) {
  const t = useTranslations("company");
  const pathname = usePathname();
  const base = `/companies/${slug}`;
  const tabs = [
    { href: base, label: t("overview"), Icon: LayoutDashboard },
    { href: `${base}/reviews`, label: t("reviews"), Icon: MessageSquareText },
    { href: `${base}/interviews`, label: t("interviews"), Icon: UsersRound },
    { href: `${base}/salaries`, label: t("salaries"), Icon: Banknote },
  ];
  return (
    <nav aria-label={t("sections")} className="grid grid-cols-2 gap-1 border-b border-border sm:flex sm:flex-wrap">
      {tabs.map((tab) => {
        const current = pathname === tab.href;
        return (
          <Link
            key={tab.href}
            href={tab.href as never}
            aria-current={current ? "page" : undefined}
            className={`inline-flex min-h-11 min-w-0 items-center gap-2 rounded-t-md border-b-2 px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-ring ${current ? "border-fg bg-surface-2 text-fg" : "border-transparent text-muted hover:text-fg"}`}
          >
            <tab.Icon aria-hidden className="size-4 shrink-0" />
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
