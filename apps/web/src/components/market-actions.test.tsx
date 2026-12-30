import type { ReactElement } from "react";
import { render, screen, within, fireEvent } from "@testing-library/react";
import { UIProvider } from "@resana/ui/provider";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { CompanyTabs } from "./company-tabs";
import { CalcTabs } from "./calc/tabs";
import { ConsoleTabs } from "./console/tabs";
import { EmployerTabs } from "./employer/tabs";
import { SummaryReport } from "./summary-report";
import { SuggestRole } from "./forms/suggest-role";

const route = vi.hoisted(() => ({ path: "" }));
vi.mock("@/i18n/navigation", () => ({ Link: "a", usePathname: () => route.path }));
afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "shafaf_in=; Max-Age=0; path=/";
});

function show(content: ReactElement, locale: "en" | "fa" = "en") {
  return render(
    <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en} timeZone="UTC">
      <UIProvider locale={locale}>{content}</UIProvider>
    </NextIntlClientProvider>,
  );
}

it("retains the suggested role for correction, prevents duplicate requests and only announces a recorded submission", async () => {
  const request = vi.fn();
  vi.stubGlobal("fetch", request);
  show(<SuggestRole initialTitle="A" />);
  const field = screen.getByRole("textbox");
  const send = screen.getByRole("button", { name: en.common.submit });
  expect(field).toHaveAttribute("maxLength", "120");
  expect(send).toBeDisabled();
  const pending = Promise.withResolvers<Response>();
  request.mockReturnValueOnce(pending.promise);
  fireEvent.change(field, { target: { value: "  Service planner  " } });
  fireEvent.click(send);
  expect(send).toBeDisabled();
  expect(field).toBeDisabled();
  fireEvent.submit(send.closest("form")!);
  expect(request).toHaveBeenCalledOnce();
  expect(request.mock.calls[0]![0]).toBe("/api/bff/role-suggestions");
  expect(JSON.parse(request.mock.calls[0]![1].body)).toEqual({ title: "Service planner" });
  pending.resolve(Response.json({ title: "Please try later" }, { status: 429 }));
  await screen.findByText("Please try later");
  expect(field).toBeEnabled();
  expect(field).toHaveValue("  Service planner  ");
  request.mockResolvedValueOnce(Response.json({ status: "pending" }, { status: 202 }));
  fireEvent.click(send);
  await screen.findByText(en.form.suggestRoleSent);
  expect(screen.queryByRole("button", { name: en.common.submit })).toBeNull();
  expect(request).toHaveBeenCalledTimes(2);
});

it("can retry a company summary report without submitting a second one during the request", async () => {
  document.cookie = "shafaf_in=1; path=/";
  const request = vi
    .fn()
    .mockResolvedValueOnce(Response.json({}, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ status: "received" }, { status: 202 }));
  vi.stubGlobal("fetch", request);
  show(<SummaryReport slug="cedar" />);
  const button = screen.getByRole("button", { name: en.company.reportSummary });
  fireEvent.click(button);
  expect(button).toBeDisabled();
  fireEvent.click(button);
  expect(request).toHaveBeenCalledOnce();
  fireEvent.click(await screen.findByRole("button", { name: en.company.reportFailed }));
  await screen.findByText(en.company.reportSent);
  expect(request.mock.calls.map(([url]) => url)).toEqual(Array(2).fill("/api/bff/companies/cedar/summary/report"));
  const keys = request.mock.calls.map(([, init]) => new Headers(init.headers).get("Idempotency-Key"));
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
  expect(screen.queryByRole("button")).toBeNull();
});

it.each(["en", "fa"] as const)("retires reporting when the summary disappears in %s", async (locale) => {
  document.cookie = "shafaf_in=1; path=/";
  const copy = locale === "en" ? en.company : fa.company;
  const request = vi.fn().mockResolvedValueOnce(Response.json({ code: "summary_not_found" }, { status: 404 }));
  vi.stubGlobal("fetch", request);
  show(<SummaryReport slug="cedar">Cited review summary</SummaryReport>, locale);
  expect(screen.getByText("Cited review summary")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: copy.reportSummary }));
  expect(await screen.findByRole("status")).toHaveTextContent(copy.summaryUnavailable);
  expect(screen.queryByText("Cited review summary")).toBeNull();
  expect(screen.queryByText(copy.reportSent)).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
  expect(request).toHaveBeenCalledOnce();
});

it("does not claim a report was recorded when the receipt is missing", async () => {
  document.cookie = "shafaf_in=1; path=/";
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json({}, { status: 202 })));
  show(<SummaryReport slug="cedar" />);
  fireEvent.click(screen.getByRole("button", { name: en.company.reportSummary }));
  expect(await screen.findByRole("button", { name: en.company.reportFailed })).toBeEnabled();
  expect(screen.queryByText(en.company.reportSent)).toBeNull();
});

it.each(["fa", "en"] as const)("marks the active calculator and company tabs in %s", (locale) => {
  const copy = locale === "en" ? en : fa;
  route.path = "/calculator/fx";
  const view = show(<CalcTabs />, locale);
  const target = screen.getByRole("link", { name: copy.calc.fx });
  expect(target).toHaveAttribute("aria-current", "page");
  expect(target).toHaveAttribute("href", "/calculator/fx");
  expect(screen.getAllByRole("link", { current: "page" })).toHaveLength(1);
  view.unmount();
  route.path = "/companies/cedar/reviews";
  show(<CompanyTabs slug="cedar" />, locale);
  const tabs = within(screen.getByRole("navigation", { name: copy.company.sections }));
  expect(tabs.getByRole("link", { name: copy.company.reviews })).toHaveAttribute("aria-current", "page");
  expect(tabs.getByRole("link", { name: copy.company.interviews })).toHaveAttribute(
    "href",
    "/companies/cedar/interviews",
  );
});

it.each([true, false])("reflects the employer owner's settings capability (%s)", (owner) => {
  route.path = "/employer/co7/reviews";
  show(<EmployerTabs company="co7" owner={owner} />);
  expect(screen.getByRole("link", { current: "page" })).toHaveAttribute("href", route.path);
  const settings = screen.queryByRole("link", { name: en.employer.settings });
  if (owner) expect(settings).toHaveAttribute("href", "/employer/co7/settings");
  else expect(settings).toBeNull();
});

it.each([true, false])(
  "does not advertise reference settings to moderators lacking the separate permission (%s)",
  (canView) => {
    route.path = "/console/moderation/case7";
    show(<ConsoleTabs canViewReference={canView} />);
    expect(screen.getByRole("link", { current: "page" })).toHaveAttribute("href", "/console/moderation");
    const reference = screen.queryByRole("link", { name: en.console.reference });
    if (canView) expect(reference).toHaveAttribute("href", "/console/reference-data");
    else expect(reference).toBeNull();
  },
);
