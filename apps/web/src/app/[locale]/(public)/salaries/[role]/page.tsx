import type { Metadata } from "next";
import { SalaryPageBody, salaryMetadata } from "@/components/salary-page";

export const revalidate = 300;
export const dynamicParams = true;
export function generateStaticParams() {
  return [];
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; role: string }>;
}): Promise<Metadata> {
  const { locale, role } = await params;
  return salaryMetadata(locale, role, undefined, false);
}

export default async function Page({ params }: { params: Promise<{ locale: string; role: string }> }) {
  const { locale, role } = await params;
  return <SalaryPageBody locale={locale as "fa" | "en"} role={role} auth={false} />;
}
