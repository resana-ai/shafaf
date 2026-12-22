import { getTranslations } from "next-intl/server";
import { AccountRail } from "@/components/account-rail";
import type { SessionUser } from "@/lib/session";

/** The signed-in sections; the console shows only to people whose token carries the moderation scope. */
export async function AccountNav({ session }: { session: SessionUser }) {
  const t = await getTranslations("nav");
  const items = [
    { href: "/me", label: t("me") },
    { href: "/contribute", label: t("contribute") },
    { href: "/employer", label: t("employer") },
    ...(session.scopes.includes("shafaf.moderation:write")
      ? [{ href: "/console/moderation", label: t("console") }]
      : []),
  ];
  return <AccountRail items={items} title={t("account")} />;
}
