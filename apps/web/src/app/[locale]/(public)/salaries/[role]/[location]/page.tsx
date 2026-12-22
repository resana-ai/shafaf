import type { Metadata } from "next";
import { SalaryPageBody, salaryMetadata } from "@/components/salary-page";

export const revalidate = 300;
export const dynamicParams = true;
export function generateStaticParams() {
  return [];
}

type P = Promise<{ locale: string; role: string; location: string }>;

export async function generateMetadata({ params }: { params: P }): Promise<Metadata> {
  const { locale, role, location } = await params;
  return salaryMetadata(locale, role, location, false);
}

export default async function Page({ params }: { params: P }) {
  const { locale, role, location } = await params;
  return <SalaryPageBody locale={locale as "fa" | "en"} role={role} segment={location} auth={false} />;
}
