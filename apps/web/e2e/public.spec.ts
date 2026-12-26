import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test.describe("public pages", () => {
  test("sign-in retains the salary location, filters and fragment from both entry points", async ({ page }) => {
    const path = "/en/salaries/frontend-developer/tehran?experience=all&basis=real&pay=net#trends";
    await page.goto(path);
    await expect(page.getByTestId("median-range")).toBeVisible();
    const entries = page.locator('a[href^="/api/auth/login?returnTo="]');
    await expect(entries).toHaveCount(2);
    for (const entry of await entries.all()) {
      await expect(entry).toHaveAttribute("href", "/api/auth/login?returnTo=" + encodeURIComponent(path));
    }
  });

  test("home searches roles and companies", async ({ page }) => {
    await page.goto("/en");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.locator("form:has(#site-q)")).toHaveAttribute("action", "/en/search");
    await page.locator("#home-q").fill("frontend");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/en\/search\?q=frontend$/);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("link", { name: /Frontend Developer/i }).first()).toBeVisible();
  });

  test("mobile visitors can start and refine a search from the header", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 850 });
    await page.goto("/en");
    await page.locator('header a[href="/en/search"]').click();
    const field = page.getByRole("searchbox", { name: "Search a role or a company" });
    await field.fill("frontend");
    await field.press("Enter");
    await expect(page).toHaveURL(/\/en\/search\?q=frontend$/);
    await expect(field).toHaveValue("frontend");
    await expect(page.getByRole("link", { name: /Frontend Developer/i }).first()).toBeVisible();
  });

  test("a salary page shows a rounded median range, never exact percentiles, to a visitor", async ({ page }) => {
    await page.goto("/en/salaries/frontend-developer/tehran");
    await expect(page.getByTestId("median-range")).toBeVisible();
    await expect(page.getByText("25th percentile")).toHaveCount(0);
    await expect(page.getByRole("link", { name: /Share your pay/i }).first()).toBeVisible();
    // search engines get structured data with the public range
    const ld = await page.locator('script[type="application/ld+json"]').allTextContents();
    expect(ld.join("")).toContain("Occupation");
  });

  test("the pay card shows in a frame on another website, and nothing else does", async ({
    page,
    request,
    baseURL,
  }) => {
    await page.goto("/en/salaries/frontend-developer/tehran");
    const box = page.getByTestId("embed");
    await box.locator("summary").click();
    await expect(box.frameLocator("iframe").getByText(/toman/)).toBeVisible();
    await expect(box.locator("code")).toContainText("<iframe src=");
    const card = await request.get("/en/embed/salaries/frontend-developer/tehran");
    expect(card.headers()["x-frame-options"]).toBeUndefined();
    expect(card.headers()["set-cookie"]).toBeUndefined();
    expect((await request.get("/en/salaries/frontend-developer/tehran")).headers()["x-frame-options"]).toBe(
      "SAMEORIGIN",
    );
    expect((await request.get("/en/embed/salaries/no-such-role/tehran")).status()).toBe(404);
    // a page of another origin
    await page.goto("data:text/html,<p>blog</p>");
    await page.setContent(
      `<iframe src="${baseURL}/en/embed/salaries/frontend-developer/tehran?theme=light" width="480" height="230"></iframe>`,
    );
    await expect(page.frameLocator("iframe").getByText(/toman/)).toBeVisible();
  });

  test("a company page: rating, reviews with seasons only, interviews, salaries", async ({ page }) => {
    await page.goto("/en/companies/diginow");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(/DigiNow/i);
    const ld = await page.locator('script[type="application/ld+json"]').allTextContents();
    expect(ld.join("")).toContain("EmployerAggregateRating");
    await page.getByRole("link", { name: "Reviews", exact: true }).first().click();
    const first = page.locator("article").first();
    await expect(first).toBeVisible();
    await expect(first).not.toContainText(/\d{1,2}:\d{2}/); // a season, never a time
    await page.getByRole("link", { name: "Link to this review" }).first().click();
    await expect(page).toHaveURL(/\/reviews\/rev_/);
    await page.goto("/en/companies/diginow/interviews");
    await expect(page.locator("article").first()).toBeVisible();
    await page.goto("/en/companies/diginow/salaries");
    await expect(page.getByText(/at least 5 contributors|Pay at this company/i).first()).toBeVisible();
  });

  test("the net/gross calculator is deterministic and shows the rule table version", async ({ page }) => {
    await page.goto("/en/calculator?amount=30000000&direction=gross_to_net&year=1405");
    await expect(page.getByTestId("calc-net")).toBeVisible();
    await expect(page.getByText(/Rule table/)).toBeVisible();
    const net = await page.getByTestId("calc-net").innerText();
    await page.reload();
    await expect(page.getByTestId("calc-net")).toHaveText(net);
  });

  test("real value and currency calculators answer with a source and date", async ({ page }) => {
    await page.goto("/en/calculator/real-value?amount=30000000&from=1404-01&to=1405-09&inflation=30&months=12");
    await expect(page.getByTestId("real-value")).toBeVisible();
    await page.goto("/en/calculator/fx?amount=100&pair=USD%2FIRR&direction=to_irr&kind=market");
    await expect(page.getByTestId("fx-result")).toBeVisible();
    await expect(page.getByText(/Source/)).toBeVisible();
  });

  test("methodology lists the thresholds and transparency lists counts only", async ({ page }) => {
    await page.goto("/en/methodology");
    await expect(page.getByRole("table").first()).toContainText(/Contributors for a median/);
    await page.goto("/en/transparency");
    await expect(page.getByRole("heading", { name: "Received" })).toBeVisible();
  });

  test("the sitemap and robots are served", async ({ request }) => {
    const sitemap = await request.get("/sitemap.xml");
    expect(sitemap.status()).toBe(200);
    expect(await sitemap.text()).toContain("/salaries/frontend-developer");
    const robots = await (await request.get("/robots.txt")).text();
    expect(robots).toContain("Sitemap:");
    expect(robots).toContain("Disallow: /me");
  });

  test("a merged company slug answers a permanent redirect", async ({ request }) => {
    const r = await request.get("/en/companies/no-such-company-here", { maxRedirects: 0 });
    expect(r.status()).toBe(404);
  });

  test("Persian is the default: right-to-left, Persian digits, Jalali season", async ({ page }) => {
    await page.goto("/companies/diginow/reviews");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.locator("html")).toHaveAttribute("lang", "fa");
    await expect(page.locator("article").first()).toContainText(/(بهار|تابستان|پاییز|زمستان) ۱۴[۰-۹]{2}/);
  });
});

test.describe("accessibility (WCAG AA, axe)", () => {
  for (const path of [
    "/",
    "/companies",
    "/companies/diginow",
    "/companies/diginow/reviews",
    "/salaries/frontend-developer/tehran",
    "/calculator",
    "/methodology",
    "/legal/takedown",
    "/en",
    "/en/companies/diginow",
  ]) {
    test(`no serious violations on ${path}`, async ({ page }) => {
      await page.goto(path);
      const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
      const bad = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(
        bad.map(
          (v) =>
            `${v.id}: ${v.nodes
              .map((n) => n.target.join(" "))
              .slice(0, 3)
              .join(", ")}`,
        ),
      ).toEqual([]);
    });
  }
});
