import { ArrowLeft, Plus, Search, Calculator, MessageSquareText } from "lucide-react";
import { Link } from "@/i18n/navigation";

export function ProductGuide({ fa }: { fa: boolean }) {
  const steps = [
    {
      Icon: Search,
      title: fa ? "نقش و شرکت را پیدا کنید" : "Find the role",
      description: fa
        ? "نام نقش را جست‌وجو کنید، سپس تجربه‌های منتشرشده دربارهٔ شرکت را بخوانید."
        : "Search for a role and read published experiences from the company.",
    },
    {
      Icon: Calculator,
      title: fa ? "خالص دریافتی را حساب کنید" : "Calculate take-home pay",
      description: fa
        ? "حقوق ناخالص را با جدول همان سال شمسی بررسی کنید. ورودی‌ها در مرورگر می‌مانند."
        : "Use the calculator for the relevant Jalali year. Inputs stay in the browser.",
    },
    {
      Icon: MessageSquareText,
      title: fa ? "تجربهٔ خود را ثبت کنید" : "Contribute an experience",
      description: fa
        ? "حقوق، نظر یا تجربهٔ مصاحبه را بدون نمایش نامتان به اشتراک بگذارید."
        : "Contribute a salary, review or interview experience without displaying your name.",
    },
  ];
  return (
    <section className="product-guide" aria-labelledby="guide-title">
      <div>
        <h2 id="guide-title">{fa ? "پیشنهاد شغلی را بسنجید" : "Evaluate an offer"}</h2>
        <p>
          {fa
            ? "با حساب رسانا تجربه‌هایتان را مدیریت کنید. گزارش‌های عمومی حقوق تنها با تعداد کافی مشارکت منتشر می‌شوند."
            : "Manage submissions through Resana. Public salary reports require enough contributions to protect contributors."}
        </p>
        <Link href="/calculator">
          {fa ? "ماشین‌حساب حقوق" : "Salary calculator"}
          <ArrowLeft aria-hidden className="size-5 ltr:rotate-180" />
        </Link>
      </div>
      <div>
        {steps.map(({ Icon, title, description }, index) => (
          <details key={title} open={index === 0}>
            <summary>
              <Icon aria-hidden />
              {title}
              <Plus aria-hidden />
            </summary>
            <p>{description}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
