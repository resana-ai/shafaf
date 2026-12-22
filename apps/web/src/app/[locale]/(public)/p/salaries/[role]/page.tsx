import type { Metadata } from "next";
import { SalaryPageBody, salaryMetadata } from "@/components/salary-page";

type P = Promise<{ locale: string; role: string }>;
type S = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata({ params }: { params: P }): Promise<Metadata> {
  const { locale, role } = await params;
  return salaryMetadata(locale, role, undefined, true);
}

/** The signed-in twin of the public page: the same URL for the visitor, rewritten here by the proxy. Never cached or indexed. */
export default async function Page({ params, searchParams }: { params: P; searchParams: S }) {
  const { locale, role } = await params;
  return <SalaryPageBody locale={locale as "fa" | "en"} role={role} auth search={await searchParams} />;
}
