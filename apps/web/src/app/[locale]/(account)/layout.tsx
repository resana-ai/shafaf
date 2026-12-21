import { CopilotTasks } from "@/components/copilot-tasks";
import { assistantHeader } from "@/lib/assistant-header";
import { copilotContext } from "@/lib/copilot";
import { setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { AccountNav } from "@/components/account-nav";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { requireSession } from "@/lib/session";

/** Signed-in pages: they read the session, so they are rendered per request and never shared from a cache. */
export const dynamic = "force-dynamic";
export const metadata = { robots: { index: false, follow: false } };

export default async function AccountLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const session = await requireSession();
  const copilot = copilotContext(session.org, session.orgs);
  return (
    <div className="account-workspace flex min-h-dvh flex-col">
      <SiteHeader assistant={assistantHeader(copilot, locale)} />
      <main
        id="main"
        className="mx-auto grid w-full max-w-7xl flex-1 grid-cols-[minmax(0,1fr)] gap-6 px-4 py-6 lg:grid-cols-[14rem_minmax(0,1fr)]"
      >
        <AccountNav session={session} />
        <div className="min-w-0">
          <CopilotTasks locale={locale} context={copilot} />
          {children}
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
