import { CopyButton } from "@resana/ui/copy-button";
import { cardCode, cardPath } from "@/lib/pay-card";
import { env } from "@/lib/env";
import { locationSegment } from "@/lib/format";

/** The pay card and the code that shows it on another website; the frame loads when the box is opened. */
export function EmbedCode({
  role,
  location,
  title,
  locale,
}: {
  role: string;
  location: string;
  title: string;
  locale: "fa" | "en";
}) {
  const fa = locale === "fa";
  const path = cardPath(locale, role, locationSegment(location));
  const code = cardCode(env().APP_URL, path, title);
  return (
    <details className="rounded-xl border border-border bg-surface p-4" data-testid="embed">
      <summary className="cursor-pointer font-medium">
        {fa ? "نمایش این بازه در سایت شما" : "Show this range on your website"}
      </summary>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <iframe src={path} title={title} loading="lazy" height={230} className="w-full max-w-[480px] border-0" />
        <div className="min-w-0 space-y-3">
          <p className="text-sm text-muted">
            {fa
              ? "این کد را در صفحهٔ آگهی یا مقاله بگذارید. عدد خودش به‌روز می‌شود و تاریخ و تعداد گزارش‌ها همیشه کنارش هست. برای رنگ روشن، ‎?theme=light را به آدرس اضافه کنید."
              : "Paste this into a job post or an article. The figure follows each new release and always shows its date and sample size. For a light background, add ?theme=light to the address."}
          </p>
          <pre dir="ltr" tabIndex={0} className="overflow-x-auto rounded-lg border border-border bg-bg p-3 text-xs">
            <code>{code}</code>
          </pre>
          <CopyButton text={code} label={fa ? "کپی کد" : "Copy code"} size="sm" />
        </div>
      </div>
    </details>
  );
}
