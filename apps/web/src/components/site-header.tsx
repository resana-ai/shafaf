import { HeaderAssistant, type CopilotEntry } from "@resana/ui/app-shell";
import { FeatureMenu } from "@/components/feature-menu";
import { Button } from "@resana/ui/button";
import { ThemeToggle } from "@resana/ui/theme";
import { Banknote, Building2, Calculator, Search } from "lucide-react";
import Form from "next/form";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { getPathname } from "@/i18n/navigation";
import { AppLink } from "@/components/app-link";
import { AuthLinks } from "@/components/auth-links";
import { Brand } from "@/components/brand";
import { Language } from "@/components/language";

/** The public header: nothing here reads a cookie, so every page under it stays cacheable. */
export async function SiteHeader({ q, assistant }: { q?: string; assistant?: CopilotEntry | undefined }) {
  const t = await getTranslations("nav");
  const common = await getTranslations("common");
  const searchPath = getPathname({ locale: await getLocale(), href: "/search" });
  return (
    <header className="site-header border-b border-border/60 bg-bg/90 backdrop-blur">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded focus:bg-surface focus:px-3 focus:py-2"
      >
        {t("skip")}
      </a>
      <div className="mx-auto flex max-w-7xl items-center gap-x-1 px-2 sm:gap-x-4 sm:px-4 py-3">
        <AppLink href="/" className="flex min-w-0 items-center gap-2">
          <Brand />
        </AppLink>
        <FeatureMenu />
        <nav
          aria-label={t("main")}
          className="order-3 hidden w-full lg:flex items-center gap-4 text-sm sm:order-none sm:w-auto"
        >
          <AppLink href="/salaries" className="inline-flex items-center gap-1.5 whitespace-nowrap hover:underline">
            <Banknote aria-hidden className="size-4 opacity-70" />
            {t("salaries")}
          </AppLink>
          <AppLink href="/companies" className="inline-flex items-center gap-1.5 whitespace-nowrap hover:underline">
            <Building2 aria-hidden className="size-4 opacity-70" />
            {t("companies")}
          </AppLink>
          <AppLink href="/calculator" className="inline-flex items-center gap-1.5 whitespace-nowrap hover:underline">
            <Calculator aria-hidden className="size-4 opacity-70" />
            {t("calculator")}
          </AppLink>
        </nav>
        <Form
          action={searchPath}
          prefetch={false}
          role="search"
          aria-label={t("search")}
          className="order-2 ms-auto hidden min-w-44 max-w-xs flex-1 items-center md:flex"
        >
          <label className="sr-only" htmlFor="site-q">
            {t("search")}
          </label>
          <div className="relative w-full">
            <Search
              aria-hidden
              className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted"
            />
            <input
              id="site-q"
              name="q"
              type="search"
              maxLength={80}
              defaultValue={q}
              placeholder={common("search")}
              className="h-9 w-full rounded-md border border-border bg-surface ps-9 pe-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
        </Form>
        <div className="order-2 ms-auto flex items-center gap-0 sm:gap-1 md:ms-0">
          {assistant ? <HeaderAssistant entry={assistant} /> : null}
          <Button asChild variant="ghost" size="icon" className="md:hidden">
            <AppLink href="/search" aria-label={t("search")}>
              <Search aria-hidden />
            </AppLink>
          </Button>
          <Suspense fallback={null}>
            <Language />
          </Suspense>
          <ThemeToggle />
          <AuthLinks />
        </div>
      </div>
    </header>
  );
}
