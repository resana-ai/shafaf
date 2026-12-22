"use client";

import { House, LogIn, LogOut } from "lucide-react";
import { Button } from "@resana/ui/button";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from "@resana/ui/dropdown-menu";
import { useLocale, useTranslations } from "next-intl";
import { useSyncExternalStore } from "react";
import { SignInHere } from "@/components/sign-in-here";
import { Link, usePathname } from "@/i18n/navigation";

const subscribe = () => () => undefined;
const signedIn = () => document.cookie.split("; ").some((part) => part === "shafaf_in=1");

/** Public pages are cached and shared, so who is signed in is read in the browser from a readable hint cookie. */
export function AuthLinks() {
  const t = useTranslations("nav");
  const locale = useLocale();
  const path = usePathname();
  const here = locale === "en" ? "/en" + (path === "/" ? "" : path) : path;
  const isIn = useSyncExternalStore(subscribe, signedIn, () => false);
  if (isIn) {
    return (
      <>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" aria-label={t("me")} className="sm:hidden">
              <House aria-hidden />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem asChild>
              <Link href="/me">
                <House aria-hidden />
                {t("me")}
              </Link>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <form action="/api/auth/logout" method="post">
              <DropdownMenuItem asChild>
                <button type="submit" className="w-full">
                  <LogOut aria-hidden />
                  {t("signout")}
                </button>
              </DropdownMenuItem>
            </form>
          </DropdownMenuContent>
        </DropdownMenu>
        <Button asChild size="sm" variant="secondary" className="hidden sm:inline-flex">
          <Link href="/me">
            <House aria-hidden /> <span className="max-sm:sr-only">{t("me")}</span>
          </Link>
        </Button>
        <form action="/api/auth/logout" method="post" className="hidden sm:block">
          <Button type="submit" size="sm" variant="ghost">
            <LogOut aria-hidden /> <span className="max-sm:sr-only">{t("signout")}</span>
          </Button>
        </form>
      </>
    );
  }
  return (
    <Button asChild size="sm">
      <SignInHere returnTo={here}>
        <LogIn aria-hidden className="max-sm:hidden" />
        <span className="max-sm:hidden">{t("signin")}</span>
        <span className="sm:hidden">{t("signinShort")}</span>
      </SignInHere>
    </Button>
  );
}
