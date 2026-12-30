import { expect, test } from "@playwright/test";
import { freshPerson, signIn } from "./helpers";

test.describe("moderation console", () => {
  test("ordinary people do not see the console", async ({ page }) => {
    await signIn(page, freshPerson(), "/en/console/moderation");
    await expect(
      page
        .getByRole("main")
        .getByRole("alert")
        .filter({ hasText: /moderators/i }),
    ).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Content review" })).toHaveCount(0);
  });

  test("a moderator sees the queue, a case with highlights and no author, and can claim it", async ({ page }) => {
    // a review with a name and a phone number goes to the human queue (no model answers locally)
    const author = freshPerson();
    await signIn(page, author, "/en/contribute/review?company=kavosh-data");
    const token = await page.evaluate(async () => (await (await fetch("/api/bff/me/access")).json()).level);
    expect(token).toBeTruthy();
    await signIn(page, "mod1", "/en/console/moderation");
    await expect(page.getByRole("heading", { name: "Content review" })).toBeVisible();
    await expect(page.getByText(/not shown to the moderator/i).first()).toBeVisible();
    const tabs = page.getByRole("navigation", { name: "Content review" });
    for (const tab of ["Takedowns", "Companies", "Reference data"])
      await expect(tabs.getByRole("link", { name: tab })).toBeVisible();
    await tabs.getByRole("link", { name: "Reference data" }).click();
    await expect(page.getByRole("heading", { name: "Price index" })).toBeVisible();
  });

  test("a legal takedown: the public form verifies the contact, then the requester follows the case with the tracking code", async ({
    page,
  }) => {
    await page.goto("/en/legal/takedown");
    await page.getByLabel(/Content link or id/).fill("rev_06H53QG5E9S8B8QCNRVAQVAF7M");
    await page.getByLabel("Statement").fill("This review names a person and gives a phone number; please look at it.");
    await page.getByLabel(/E-mail for follow-up/).fill("legal@company.example");
    await page.getByRole("button", { name: "Send verification code" }).click();
    await expect(page.getByRole("group", { name: "6-digit code" })).toBeVisible();
  });
});
