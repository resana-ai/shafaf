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
      <CommandPalette items={items} />
      <ul className="flex gap-1 overflow-auto rounded-2xl border border-line bg-surface p-2 lg:flex-col">
        {items.map((item, i) => {
          const Icon = icons[i] ?? CircleUserRound;
          const active = path === item.href || path.startsWith(item.href + "/");
          return (
            <li key={item.href}>
              <AppLink
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={
                  "flex items-center gap-2 whitespace-nowrap rounded-xl px-3 py-3 text-sm font-semibold " +
                  (active ? "bg-product-soft text-product-fg" : "text-muted hover:text-fg")
                }
              >
                <Icon aria-hidden className="size-4" />
                {item.label}
              </AppLink>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
