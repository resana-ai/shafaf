import { Alert } from "@resana/ui/alert";
import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { ConsoleTabs } from "@/components/console/tabs";
import { requireSession } from "@/lib/session";

/** Internal staff only: the token must carry the moderation scope (only staff clients get it); the API checks membership again on every call. */
export default async function ConsoleLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("console");
  const session = await requireSession();
  if (!session.scopes.includes("shafaf.moderation:write"))
    return (
      <div>
        <PageHeader title={t("title")} />
        <Alert tone="danger" role="alert">
          {t("noAccess")}
        </Alert>
      </div>
    );
  return (
    <div>
      <PageHeader title={t("title")} description={t("noAuthor")} />
      <ConsoleTabs canViewReference={session.scopes.includes("shafaf.reference:write")} />
      {children}
    </div>
  );
}
