"use client";
import { BriefcaseBusiness, ChartColumnIncreasing, CircleUserRound, FilePlus2, ShieldCheck } from "lucide-react";
import { usePathname } from "@/i18n/navigation";
import { AppLink } from "./app-link";
import { CommandPalette } from "./command-palette";

const icons = [CircleUserRound, FilePlus2, BriefcaseBusiness, ShieldCheck];
export function AccountRail({ items, title }: { items: { href: string; label: string }[]; title: string }) {
  const path = usePathname();
  return (
    <nav aria-label={title} className="min-w-0 self-start lg:sticky lg:top-24">
      <h2 className="mb-4 hidden items-center gap-2 text-sm font-semibold lg:flex">
        <ChartColumnIncreasing className="size-5 text-product-fg" aria-hidden />
        {title}
      </h2>
      <CommandPalette key={path} items={items} />
      <ul
        className={`grid gap-1 rounded-2xl border border-line bg-surface p-2 lg:grid-cols-1 ${items.length > 3 ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-3"}`}
      >
        {items.map((item, i) => {
          const Icon = icons[i] ?? CircleUserRound;
          const active = path === item.href || path.startsWith(item.href + "/");
          return (
            <li key={item.href} className="min-w-0">
              <AppLink
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={
                  "flex h-full min-h-11 flex-col items-center justify-center gap-1 rounded-xl px-1 py-2 text-center text-xs font-semibold [overflow-wrap:anywhere] sm:flex-row sm:gap-2 sm:text-sm lg:justify-start lg:px-3 lg:py-3 lg:text-start " +
                  (active ? "bg-product-soft text-product-fg" : "text-muted hover:text-fg")
                }
              >
                <Icon aria-hidden className="size-4 shrink-0" />
                {item.label}
              </AppLink>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
