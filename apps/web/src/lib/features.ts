import { Search, Calculator, Building2 } from "lucide-react";

export function features(fa: boolean) {
  return [
    {
      href: "/salaries",
      Icon: Search,
      device: "report" as const,
      label: fa ? "داده‌های حقوق" : "Salary data",
      instructions: fa
        ? "نقش و سطح تجربه را انتخاب کنید. بازهٔ حقوق و تعداد مشارکت‌ها را کنار هم بخوانید. وقتی داده برای انتشار امن کافی نباشد، آماری نمایش داده نمی‌شود."
        : "Choose a role and experience level. Read the range alongside the sample size. Results are withheld when there are too few contributions.",
    },
    {
      href: "/calculator",
      Icon: Calculator,
      device: "calculator" as const,
      label: fa ? "ماشین‌حساب حقوق" : "Salary calculator",
      instructions: fa
        ? "سال شمسی، میزان حقوق و مزایا را وارد کنید. جدول‌های همان سال برای محاسبه به کار می‌روند. قبل از مقایسهٔ دو پیشنهاد، واحد پول و دورهٔ پرداخت را یکسان کنید."
        : "Enter the Jalali year, salary and benefits. Calculations use that year’s tables. Use the same currency and pay period when comparing offers.",
    },
    {
      href: "/companies",
      Icon: Building2,
      device: "campus" as const,
      label: fa ? "شرکت‌ها" : "Companies",
      instructions: fa
        ? "نام شرکت را جست‌وجو کنید. تجربه‌های کاری و مصاحبه‌ها را در کنار تاریخ ثبتشان بخوانید. برای افزودن تجربه، وارد شوید و اطلاعات هویتی افراد را در متن ننویسید."
        : "Search for a company. Read interview and workplace experiences alongside their submission dates. Sign in to contribute and omit identifying details about other people.",
    },
  ] as const;
}
