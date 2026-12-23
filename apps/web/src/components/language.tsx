"use client";

import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { usePathname } from "@/i18n/navigation";

/** Persian ⇄ English for the page being read (query strings are kept by the links on the page). */
export function Language() {
  const pathname = usePathname();
  const rest = pathname === "/" ? "" : pathname;
  return (
    <LocaleSwitcher
      options={[
        { locale: "fa", href: rest || "/" },
        { locale: "en", href: `/en${rest}` },
      ]}
    />
  );
}
