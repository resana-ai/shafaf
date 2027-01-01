import { ProductIcon } from "@resana/ui/product-icon";
import { getTranslations } from "next-intl/server";
import { BRAND_ID } from "@/lib/constants";

/** Product icon + name; a Server Component so the SVG art stays off the client bundle. */
export async function Brand({ org }: { org?: string | null }) {
  const t = await getTranslations("meta");
  return (
    <>
      <ProductIcon product={BRAND_ID} size={36} />
      <div className="min-w-0 leading-tight max-[409px]:[.account-workspace_.site-header_&]:sr-only">
        <p className="truncate text-sm font-bold sm:text-base">{t("name")}</p>
        {org ? (
          <p dir="auto" title={org} className="hidden truncate text-xs text-muted sm:block">
            {org}
          </p>
        ) : null}
      </div>
    </>
  );
}
