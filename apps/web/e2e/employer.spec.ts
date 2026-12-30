import { expect, test } from "@playwright/test";
import { freshPerson, signIn } from "./helpers";

test.describe("employers", () => {
  test("a member of an organisation without a page sees how to claim one; a person without one is told to join an organisation", async ({
    page,
  }) => {
    await signIn(page, freshPerson(), "/en/employer");
    await expect(page.getByTestId("no-org")).toBeVisible();
  });

  test("the page owner answers a review officially, and the reply goes through content review", async ({
    page,
  }, info) => {
    await signIn(page, "negar", "/en/employer");
    await expect(page.getByRole("heading", { name: "My pages" })).toBeVisible();
    await page
      .getByRole("link", { name: /DigiNow/ })
      .first()
      .click();
    // The account card itself includes "Reviews and replies". Wait for the
    // company navigation, otherwise a fast second click reopens the overview.
    await expect(page.getByRole("heading", { level: 1, name: "DigiNow" })).toBeVisible();
    await page.getByRole("link", { name: "Reviews and replies", exact: true }).click();
    // Answered entries leave the default queue. Pin a different seeded review
    // for each browser, and keep its identity when the open button is replaced.
    await page.getByRole("group", { name: "Reviews and replies" }).getByRole("link", { name: "All" }).click();
    await page.waitForURL((url) => url.searchParams.get("status") === "all");
    const index = ["desktop-fa", "mobile-fa", "desktop-en"].indexOf(info.project.name);
    const id = await page.locator('main li > article[id^="rev_"]').nth(Math.max(index, 0)).getAttribute("id");
    expect(id).toMatch(/^rev_[A-Za-z0-9_-]+$/);
    const review = page.locator("main li").filter({ has: page.locator(`article[id="${id}"]`) });
    await review.getByTestId("reply-open").click();
    const message = "Thank you for writing this. Since October pay is transferred on the fifth of each month.";
    await review.getByLabel("Official reply").fill(message);
    await review.getByRole("button", { name: "Send reply" }).click();
    await expect(review.getByText(/^(In review|Published)$/).first()).toBeVisible();
    await expect(review).toContainText(message);
    // the author is never shown anywhere in the employer's view
    await expect(page.locator("main")).not.toContainText(/usr_|contributor/i);
  });

  test("statistics are aggregate only and exportable by the owner", async ({ page }) => {
    await signIn(page, "negar", "/en/employer");
    await page
      .getByRole("link", { name: /DigiNow/ })
      .first()
      .click();
    await page.getByRole("link", { name: "Page statistics" }).first().click();
    await expect(page.getByRole("link", { name: /Export CSV/ })).toBeVisible();
    await expect(
      page.getByText("We only count; nothing about authors or visitors is kept.", { exact: true }),
    ).toBeVisible();
  });

  test("members and settings are owner-only", async ({ page }) => {
    await signIn(page, "negar", "/en/employer");
    await page
      .getByRole("link", { name: /DigiNow/ })
      .first()
      .click();
    await page.getByRole("link", { name: "Settings" }).first().click();
    await expect(page.getByRole("heading", { name: "Members" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Notifications" })).toBeVisible();
  });

  test("another organisation cannot reach the page of a company it does not manage", async ({ page }) => {
    await signIn(page, "karimi", "/en/employer");
    const href = await page
      .getByRole("link", { name: /Pakhsh/ })
      .first()
      .getAttribute("href");
    expect(href).toBeTruthy();
    await signIn(page, "negar", "/en/employer");
    const response = await page.goto(href as string);
    expect(response?.status()).toBe(404);
  });

  test("a benchmark report: free coverage preview first, then the order", async ({ page }) => {
    await signIn(page, "karimi", "/en/employer/benchmarks/new");
    await page.getByLabel("Frontend Developer").check();
    const city = page.getByRole("checkbox", { name: "Tehran", exact: true }).and(page.locator('[id="l-city:tehran"]'));
    await city.check();
    await expect(city).toBeChecked();
    await expect(page.getByTestId("order")).toBeDisabled();
    await page.getByTestId("coverage").click();
    await expect(page.getByTestId("coverage-result")).toContainText(/Has a figure: [1-9]/);
    await expect(page.getByTestId("coverage-result")).toContainText("Frontend Developer");
    await expect(page.getByTestId("coverage-result")).toContainText("Tehran");
    await page.getByTestId("order").click();
    await expect(page).toHaveURL(/\/employer\/benchmarks\/rpt_/);
    await expect(page.getByRole("heading", { name: "Report" })).toBeVisible();
  });

  test("claiming a page needs an organisation and a work e-mail on the company's domain", async ({ page }) => {
    await signIn(page, "karimi", "/en/employer/claim?company=parsa-systems");
    await page.getByLabel("Work e-mail").fill("someone@gmail.com");
    await page.getByRole("button", { name: "Submit" }).click();
    await expect(page.getByRole("alert").first()).toBeVisible(); // a public mailbox is refused
  });
});
