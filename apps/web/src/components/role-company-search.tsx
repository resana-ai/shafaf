import { Button } from "@resana/ui/button";
import { Search } from "lucide-react";
import Form from "next/form";
import { getLocale, getTranslations } from "next-intl/server";
import { getPathname } from "@/i18n/navigation";

/** The narrow header links to /search, so that page needs its own usable search field. */
export async function RoleCompanySearch({ query }: { query?: string }) {
  const id = query === undefined ? "home-q" : "results-q";
  const t = await getTranslations();
  const action = getPathname({ locale: await getLocale(), href: "/search" });
  return (
    <Form
      action={action}
      prefetch={false}
      role="search"
      aria-label={t("home.searchPlaceholder")}
      className="flex w-full max-w-xl gap-2"
    >
      <label htmlFor={id} className="sr-only">
        {t("nav.search")}
      </label>
      <input
        id={id}
        name="q"
        type="search"
        maxLength={80}
        defaultValue={query}
        placeholder={t("home.searchPlaceholder")}
        className="h-12 min-w-0 w-full rounded-lg border border-border bg-surface px-4 text-base outline-none focus-visible:ring-2 focus-visible:ring-ring"
      />
      <Button type="submit" size="lg">
        <Search aria-hidden /> {t("common.search")}
      </Button>
    </Form>
  );
}
