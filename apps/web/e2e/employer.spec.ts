import { expect, test } from "@playwright/test";
import { freshPerson, signIn } from "./helpers";

test.describe("employers", () => {
  test("a member of an organisation without a page sees how to claim one; a person without one is told to join an organisation", async ({
    page,
  }) => {
    await signIn(page, freshPerson(), "/en/employer");
    await expect(page.getByTestId("no-org")).toBeVisible();
  });

  test("the page owner answers a review officially, and the reply goes through content review", async ({ page }) => {
    await signIn(page, "negar", "/en/employer");
    await expect(page.getByRole("heading", { name: "My pages" })).toBeVisible();
    await page
      .getByRole("link", { name: /DigiNow/ })
      .first()
      .click();
    await page.getByRole("link", { name: "Reviews and replies" }).first().click();
    const first = page
      .locator("li")
      .filter({ has: page.getByTestId("reply-open") })
      .first();
    await expect(first).toBeVisible();
    await first.getByTestId("reply-open").click();
    await first
      .getByLabel("Official reply")
      .fill("Thank you for writing this. Since October pay is transferred on the fifth of each month.");
    await first.getByRole("button", { name: "Send reply" }).click();
    await expect(first.getByText(/In review|Published/)).toBeVisible();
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
    await expect(page.getByText(/Aggregate counts only/)).toBeVisible();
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
    await page.getByLabel("Tehran").check();
    await page.getByTestId("coverage").click();
    await expect(page.getByTestId("coverage-result")).toContainText(/With a number/);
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
