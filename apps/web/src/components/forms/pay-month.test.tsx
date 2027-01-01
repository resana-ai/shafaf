import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { useState } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { JalaliMonth, PayMonth } from "./pay-parts";
import { SalaryWizard } from "./salary-wizard";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  // 1 Dey 1405, 00:00 Tehran.
  vi.setSystemTime(new Date("2026-12-21T20:30:00Z"));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function PayDate({ locale }: { locale: "fa" | "en" }) {
  const [value, setValue] = useState("");
  return (
    <>
      <PayMonth value={value} onChange={setValue} locale={locale} />
      <output>{value}</output>
    </>
  );
}

function select(label: string) {
  return screen.getByRole<HTMLSelectElement>("combobox", { name: label });
}
const values = (select: HTMLSelectElement) => Array.from(select.options, (o) => o.value);
const change = (node: Element, value: string) => fireEvent.change(node, { target: { value } });

it.each(["en", "fa"] as const)("offers exactly this month and the preceding 36 months in %s", (locale) => {
  const messages = locale === "en" ? en : fa;
  const t = messages.form;
  render(
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
      <PayDate locale={locale} />
    </NextIntlClientProvider>,
  );
  const year = select(t.period + ": " + t.year);
  const month = () => select(t.period + ": " + t.month);
  expect(values(year)).toEqual(["", "1405", "1404", "1403", "1402"]);
  change(year, "1402");
  expect(values(month())).toEqual(["10", "11", "12"]);
  expect(screen.getByRole("status")).toHaveTextContent("1402-10");
  change(month(), "12");
  expect(screen.getByRole("status")).toHaveTextContent("1402-12");
  change(year, "1403");
  expect(values(month())).toHaveLength(12);
  expect(screen.getByRole("status")).toHaveTextContent("1403-12");
  change(year, "1405");
  expect(values(month())).toHaveLength(10);
  expect(screen.getByRole("status")).toHaveTextContent("1405-10");
  change(year, "");
  expect(screen.getByRole("status")).toBeEmptyDOMElement();
});

it("keeps the longer calculator history and all its months available", () => {
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <JalaliMonth locale="en" label="From" years={11} value="1395-01" onChange={vi.fn()} />
    </NextIntlClientProvider>,
  );
  expect(values(select("From: Year"))).toHaveLength(11);
  expect(values(select("From: Month"))).toHaveLength(12);
});

it("shows the actual selected pay month before submission and sends the same period both times", async () => {
  const api = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ warnings: [] }))
    .mockResolvedValueOnce(Response.json({ id: "salary", access: { unlock_until: "2027-12-22" } }));
  vi.stubGlobal("fetch", api);
  const role = { id: "r", slug: "designer", label: "Designer" };
  const locations = [{ id: "city:tehran", name_fa: "تهران", name_en: "Tehran" }];
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <SalaryWizard locale="en" initialRole={role} locations={locations} />
    </NextIntlClientProvider>,
  );
  const next = () => fireEvent.click(screen.getByRole("button", { name: en.common.next }));
  next();
  change(screen.getByRole("textbox", { name: en.form.net }), "۴۲ میلیون");
  fireEvent.click(screen.getByText(en.form.more));
  change(select(en.form.period + ": Year"), "1402");
  next();
  expect(await screen.findByText("Dey 1402")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: en.common.submit }));
  await screen.findByTestId("salary-accepted");
  expect(api.mock.calls.map(([, request]) => JSON.parse(request.body).period)).toEqual(["1402-10", "1402-10"]);
});
