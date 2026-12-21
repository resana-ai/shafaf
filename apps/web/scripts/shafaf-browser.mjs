import { chromium } from "@playwright/test";
import { readFileSync } from "node:fs";
const [org, token, role] = JSON.parse(readFileSync(0, "utf8"));
const base = "http://127.0.0.1:3610";
const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH,
  args: ["--disable-dev-shm-usage", "--disable-gpu"],
});
const page = await browser.newPage({
  viewport: { width: 1440, height: 1000 },
  timezoneId: "Asia/Tehran",
});
await page.context().addCookies(
  [
    ["shafaf_session", token],
    ["shafaf_org", org],
    ["shafaf_in", "1"],
  ].map(([name, value]) => ({
    url: base,
    name,
    value,
    httpOnly: name !== "shafaf_in",
    sameSite: "Lax",
  })),
);
page.setDefaultTimeout(20000);
const btn = (name) => page.getByRole("button", { name, exact: true });
const shot = async (name) => {
  await page.screenshot({
    path: process.env.SHOT_DIR + "/shafaf-" + name + ".png",
    fullPage: true,
  });
};
page.on("response", (resp) => {
  if (resp.url().includes("/api/bff/"))
    console.log("BFF", new URL(resp.url()).pathname.split("/").slice(0, 5).join("/"), resp.status());
});
try {
  await page.goto(base + "/en/contribute/salary?role=" + encodeURIComponent(role), { waitUntil: "networkidle" });
  await btn("Next").click();
  await page.getByLabel("Net pay", { exact: true }).fill("45000000");
  await page.getByText("Hourly", { exact: true }).click();
  await btn("Next").click();
  await page.getByText(/Hourly pay cannot/).waitFor();
  await page.getByText("Monthly", { exact: true }).click();
  await page
    .locator("summary")
    .filter({ has: page.locator("span") })
    .last()
    .click();
  await page.getByText("Supplementary insurance", { exact: true }).click();
  await btn("Next").click();
  await btn("Submit").waitFor();
  await shot("review");
  await btn("Submit").click();
  await page.getByTestId("salary-accepted").waitFor();
  console.log("Salary browser accepted");
  await page.goto(base + "/en/me/contributions", { waitUntil: "networkidle" });
  await btn("Edit pay").click();
  await page.getByLabel(/New net amount/).fill("48000000");
  await page.getByLabel(/New gross amount/).fill("56000000");
  await shot("edit");
  await btn("Save").click();
  await page.getByRole("dialog").waitFor({ state: "hidden" });
  console.log("Salary browser corrected");
  await page.goto(base + "/en/employer/benchmarks/new", {
    waitUntil: "networkidle",
  });
  await page.getByText("Frontend Developer", { exact: true }).first().click();
  await page.getByTestId("coverage").click();
  await page.getByTestId("coverage-result").waitFor();
  await page.getByText("Frontend Developer", { exact: true }).first().click();
  if (!(await page.getByTestId("order").isDisabled())) throw Error("Stale order accepted");
  await page.getByTestId("coverage-result").waitFor({ state: "hidden" });
  await page.getByText("Frontend Developer", { exact: true }).first().click();
  await page.getByTestId("coverage").click();
  await page.getByTestId("coverage-result").waitFor();
  await shot("coverage");
  await page.getByTestId("order").click();
  await btn("Pay for this report").waitFor();
  await shot("unpaid");
  await page.route("https://**/*", (route) => route.abort());
  const paid = page.waitForResponse((r) => r.url().endsWith("/checkout"));
  await btn("Pay for this report").click({ noWaitAfter: true });
  if ((await paid).status() !== 200) throw Error("Checkout failed");
  console.log("Salary checkout initiated");
} catch (err) {
  await shot("failure").catch(() => {});
  console.log(
    (
      await page
        .locator("body")
        .innerText()
        .catch(() => "")
    ).slice(-450),
  );
  throw err;
} finally {
  await browser.close();
}
