import "server-only";
import { notFound } from "next/navigation";
import { call, optional } from "./api";
import { requireSession, type SessionUser } from "./session";
import type { Company } from "./types";

export interface MyPage extends Company {
  role: "owner" | "editor";
  core_linked: boolean;
  version: number;
}

export interface EmployerContext {
  session: SessionUser;
  page: MyPage;
}

/** The page of the active organisation that the caller manages (a 404 for any other company: nothing is revealed about it). */
export async function employerPage(companyId: string): Promise<EmployerContext> {
  const session = await requireSession();
  if (!session.org) notFound();
  const mine = await call<{ items: MyPage[] }>("/v1/employer/companies", { auth: true });
  const page = optional(mine)?.items.find((c) => c.id === companyId);
  if (!page) notFound();
  return { session, page };
}
