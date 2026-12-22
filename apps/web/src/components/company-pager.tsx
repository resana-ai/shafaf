import { CursorPager } from "@resana/ui/pagination";

export interface CompanyCursors {
  next_cursor?: string | null;
  previous_cursor?: string | null;
  has_previous: boolean;
}

/** Both ranked search offsets and directory keysets come from the API. Never parse them here. */
export function CompanyPager({
  locale,
  page,
  filters,
}: {
  locale: "en" | "fa";
  page: CompanyCursors;
  filters: Record<string, string>;
}) {
  const fa = locale === "fa";
  function href(cursor?: string | null) {
    const query = new URLSearchParams(filters);
    query.delete("cursor");
    if (cursor) query.set("cursor", cursor);
    return `${fa ? "" : "/en"}/companies${query.size ? `?${query}` : ""}`;
  }
  if (!page.has_previous && !page.next_cursor) return null;
  return (
    <CursorPager
      prevHref={page.has_previous ? href(page.previous_cursor) : null}
      nextHref={page.next_cursor ? href(page.next_cursor) : null}
      prevLabel={fa ? "صفحهٔ قبل" : "Previous"}
      nextLabel={fa ? "صفحهٔ بعد" : "Next"}
      summary={
        page.has_previous ? (
          <a href={href()} className="inline-flex min-h-10 items-center underline underline-offset-4">
            {fa ? "صفحهٔ اول" : "First page"}
          </a>
        ) : null
      }
    />
  );
}
