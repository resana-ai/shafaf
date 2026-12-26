import { expect, type Page } from "@playwright/test";

export const IDP = process.env.IDP_URL ?? "http://localhost:9610";

/** Sign in through the real OIDC flow against the development IdP (or Core): a named persona, or a person made up for this test. */
export async function signIn(
  page: Page,
  who: string | { sub: string; name?: string },
  returnTo = "/en/me",
): Promise<void> {
  await page.goto(`/api/auth/login?returnTo=${encodeURIComponent(returnTo)}`);
  if (typeof who === "string") {
    await page.click(`a[href*="persona=${who}"]`);
  } else {
    // the IdP page lists personas; a custom person is a ready-made authorize URL
    const url = new URL(page.url());
    url.searchParams.set("sub", who.sub);
    url.searchParams.set("name", who.name ?? who.sub);
    await page.goto(url.toString());
  }
  await page.waitForURL((url) => url.origin === new URL(page.url()).origin && !url.pathname.startsWith("/api/auth"), {
    timeout: 30_000,
  });
  await expect(page.context().cookies()).resolves.toEqual(
    expect.arrayContaining([expect.objectContaining({ name: "shafaf_in" })]),
  );
}

/** A person nobody has used before, so contribution caps and access never leak between runs. */
export function freshPerson(): { sub: string; name: string } {
  const id = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  return { sub: `usr_e2e_${id}`, name: `E2E ${id}` };
}
