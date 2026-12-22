import type { Metadata } from "next";
import { SalaryPageBody, salaryMetadata } from "@/components/salary-page";

type P = Promise<{ locale: string; role: string; location: string }>;
type S = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata({ params }: { params: P }): Promise<Metadata> {
  const { locale, role, location } = await params;
  return salaryMetadata(locale, role, location, true);
}

export default async function Page({ params, searchParams }: { params: P; searchParams: S }) {
  const { locale, role, location } = await params;
  return (
    <SalaryPageBody locale={locale as "fa" | "en"} role={role} segment={location} auth search={await searchParams} />
  );
}
