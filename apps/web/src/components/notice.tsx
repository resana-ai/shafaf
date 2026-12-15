import { Alert } from "@resana/ui/alert";
import { getTranslations } from "next-intl/server";

/** First value of a search param. */
export function param(params: Record<string, string | string[] | undefined>, key: string): string | undefined {
  const value = params[key];
  const first = Array.isArray(value) ? value[0] : value;
  return first === "" ? undefined : first;
}

/** A line under the page title: a thing that is empty or limited on purpose. */
export async function Note({ children }: { children: React.ReactNode }) {
  return (
    <Alert tone="info" className="my-4">
      {children}
    </Alert>
  );
}

export async function Problem({ code }: { code?: string }) {
  const t = await getTranslations("errors");
  return (
    <Alert tone="danger" role="alert" className="my-4">
      {code ?? t("genericBody")}
    </Alert>
  );
}
