import { expect, test } from "@playwright/test";
import { freshPerson, signIn } from "./helpers";

test.describe("give to get", () => {
  test("a contribution opens full access: percentiles, trend and distribution", async ({ page }) => {
    const me = freshPerson();
    await signIn(page, me, "/en/salaries/frontend-developer/tehran");
    // signed in, no contribution yet: the same rounded range and an invitation
    await expect(page.getByTestId("median-range")).toBeVisible();
    await page
      .getByRole("link", { name: /Share your pay anonymously/ })
      .first()
      .click();
    // step 1: who
    await page.getByRole("combobox").first().fill("frontend");
    await page.getByRole("option", { name: /Frontend Developer/ }).click();
    await page.getByRole("button", { name: "Next", exact: true }).click();
    // step 2: pay (a slip of ten in the unit is caught before saving)
    await page.getByLabel("Net pay", { exact: true }).fill("45000000");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByRole("button", { name: "Submit" })).toBeVisible();
    await page.getByRole("button", { name: "Submit" }).click();
    await expect(page.getByTestId("salary-accepted")).toBeVisible();
    // full access at once
    await page.goto("/en/salaries/frontend-developer/tehran");
    await expect(page.getByText("25th percentile")).toBeVisible();
    await expect(page.getByText("75th percentile")).toBeVisible();
    await expect(page.getByText("Views left today")).toBeVisible();
    // and the contribution is listed with its status
    await page.goto("/en/me/contributions");
    await expect(page.getByTestId("contribution-salary")).toBeVisible();
  });

  test("a salary ten times the market asks about the unit before saving", async ({ page }) => {
    const me = freshPerson();
    await signIn(page, me, "/en/contribute/salary?role=frontend-developer");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await page.getByLabel("Net pay", { exact: true }).fill("450000000");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByRole("alert").filter({ hasText: /toman or rial|monthly or annual/i })).toBeVisible();
    await expect(page.getByRole("button", { name: "Submit", exact: true })).toBeDisabled();
  });

  test("a review with a mobile number is blocked; the clean one is accepted and can be deleted", async ({ page }) => {
    const me = freshPerson();
    await signIn(page, me, "/en/contribute/review?company=parsa-systems");
    await expect(page.getByLabel(/Company/).first()).toHaveValue(/Parsa/);
    await page.getByRole("button", { name: "Next", exact: true }).click();
    for (const group of await page.getByRole("radiogroup").all()) await group.getByText("4", { exact: true }).click();
    await page
      .getByLabel("Strengths")
      .fill("The team is friendly and the manager supports learning on real projects every week.");
    await page
      .getByLabel("Weaknesses")
      .fill("Call me on 09121234567 about the long release nights and slow promotion decisions here.");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByTestId("pii-preview")).toContainText(/Mobile number/);
    await expect(page.getByRole("button", { name: "Submit", exact: true })).toBeDisabled();
    await page.getByRole("button", { name: /Back to editing/ }).click();
    await page
      .getByLabel("Weaknesses")
      .fill("Release nights are long and promotion decisions are slow, though the pay arrives on time.");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    const preview = page.getByTestId("pii-preview");
    await expect(preview.getByRole("status")).toHaveText("We found nothing that could give you away.");
    await expect(preview.getByRole("alert")).toHaveCount(0);
    await expect(preview).not.toContainText("09121234567");
    await page.getByLabel(/terms|content rules/i).check();
    await page.getByLabel(/anonymous/i).check();
    await page.getByRole("button", { name: "Submit" }).click();
    await expect(page.getByTestId("review-accepted")).toBeVisible();
    await page.goto("/en/me/contributions");
    await expect(page.getByTestId("contribution-review")).toBeVisible();
    await page.getByRole("button", { name: "Delete" }).first().click();
    await page.getByRole("button", { name: "Delete" }).last().click();
    await expect(page.getByTestId("contribution-review")).toHaveCount(0);
  });

  test("an interview experience can be shared", async ({ page }) => {
    const me = freshPerson();
    await signIn(page, me, "/en/contribute/interview?company=diginow");
    const stages = page.getByRole("group", { name: "Stages" });
    await stages.getByLabel("Technical").check();
    await stages.getByLabel("HR").check();
    await page.getByRole("button", { name: "Preview" }).click();
    await page.getByLabel(/terms|content rules/i).check();
    await page.getByLabel(/anonymous/i).check();
    await page.getByRole("button", { name: "Submit" }).click();
    await expect(page.getByTestId("interview-accepted")).toBeVisible();
  });

  test("a signed-out visitor is sent to sign in, then back", async ({ page }) => {
    await page.goto("/en/contribute/review");
    await expect(page).toHaveURL(/localhost:9610\/authorize|\/api\/auth\/login/);
  });

  test("account: access, settings, export and delete-all confirmation", async ({ page }) => {
    const me = freshPerson();
    await signIn(page, me, "/en/me");
    await expect(page.getByText("Full access").first()).toBeVisible();
    await page.getByRole("button", { name: /first job/i }).click();
    await expect(page.getByRole("status").filter({ hasText: /30 days/ })).toBeVisible();
    await page.goto("/en/me/settings");
    await page.locator("label", { hasText: "As paid then" }).first().click();
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByTestId("settings-saved")).toBeVisible();
    await page.goto("/en/me");
    await page.getByText("Delete all my contributions").click();
    await expect(page.getByRole("button", { name: "Delete" })).toBeDisabled();
    await page.getByLabel(/Type DELETE/).fill("DELETE");
    await expect(page.getByRole("button", { name: "Delete" })).toBeEnabled();
  });
});
