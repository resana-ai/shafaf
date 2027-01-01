import type { ReactElement } from "react";
import { UIProvider } from "@resana/ui/provider";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { FxCalculator, NetGrossCalculator, RealValueCalculator } from "./calculators";

// These cases check the rendering and units of a supplied response. They neither
// implement tax/rate decisions nor assert that an example table is approved.
const t = en.calc;
const net = {
  gross: 1000000,
  net: 850000,
  tax: 100000,
  employee_insurance: 50000,
  employer_insurance: 20000,
  employer_cost: 1020000,
  breakdown: [],
  ruleset: { year: 1404, version: "draft", reviewed: false, effective_from: "2025-03-21", source_ref: "" },
  notes: ["Illustrative figures only"],
};
const fx = {
  amount: 800000,
  rate: 400000,
  pair: "USD/IRR",
  source: "Local reference",
  note: "Example exchange",
  rate_date: "2025-05-22",
  kind: "market",
};
const click = (text: string) => fireEvent.click(screen.getByRole("button", { name: text }));
const type = (text: string, index = 0) =>
  fireEvent.change(screen.getAllByRole("textbox")[index]!, { target: { value: text } });
const radio = (text: string) => fireEvent.click(screen.getByRole("radio", { name: text }));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  history.replaceState(null, "", "/");
});

function draw(view: ReactElement, search = "", locale: "en" | "fa" = "en") {
  history.replaceState(null, "", (locale === "en" ? "/en" : "") + "/calculator" + search);
  const api = vi.fn();
  vi.stubGlobal("fetch", api);
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : fa} timeZone="UTC">
      <UIProvider locale={locale}>{view}</UIProvider>
    </NextIntlClientProvider>,
  );
  return {
    api,
    result(data: unknown, status = 200) {
      api.mockResolvedValueOnce(Response.json(data, { status }));
    },
    body(index = 0) {
      return JSON.parse(api.mock.calls[index]![1].body);
    },
  };
}

it("makes exactly one request for a new calculation, retains the review warning and drops stale figures on edit", async () => {
  const { api, body, result } = draw(<NetGrossCalculator currentYear={1405} locale="en" />);
  type("۸۵٬۰۰۰");
  type("۲", 1);
  radio(t.netToGross);
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "1404" } });
  result(net);
  click(t.compute);
  await screen.findByText(t.unreviewed);
  expect(api).toHaveBeenCalledOnce();
  expect(body()).toEqual({ amount: 850000, year: 1404, allowances: { children: 2 }, direction: "net_to_gross" });
  expect(screen.getByTestId("calc-gross")).toHaveTextContent("100,000");
  expect(screen.getByText(net.notes[0]!)).toBeVisible();
  expect(new URLSearchParams(location.search).get("direction")).toBe("net_to_gross");
  type("25m");
  expect(screen.queryByTestId("calc-gross")).toBeNull();
  expect(screen.queryByText(t.share)).toBeNull();
});

it("hydrates a shared link once and does not hide a server refusal behind a previous result", async () => {
  const { api, result, body } = draw(
    <NetGrossCalculator currentYear={1405} locale="en" />,
    "?amount=85k&year=1404&direction=net_to_gross&children=2",
  );
  result(net);
  await screen.findByText(t.breakdown);
  expect(body()).toMatchObject({ amount: 850000, direction: "net_to_gross", year: 1404 });
  result({ title: "No matching reference year" }, 422);
  click(t.compute);
  await screen.findByText("No matching reference year");
  expect(screen.queryByTestId("calc-net")).toBeNull();
  expect(api).toHaveBeenCalledTimes(2);
});

it("restores the displayed Jalali year and exact localized inputs on an older link", async () => {
  const search = new URLSearchParams({ amount: "۸۵٬۰۰۰٫۵", year: "۱۳۹۹", children: "۲" });
  const { result, body, api } = draw(<NetGrossCalculator currentYear={1405} locale="fa" />, "?" + search, "fa");
  result({ ...net, ruleset: { ...net.ruleset, year: 1399 } });
  await screen.findByTestId("calc-net");
  expect(screen.getByRole("combobox")).toHaveValue("1399");
  expect(screen.getByRole("option", { name: "۱۳۹۹" })).toBeInTheDocument();
  expect(body()).toMatchObject({ amount: 850005, year: 1399, allowances: { children: 2 } });
  expect(api).toHaveBeenCalledOnce();
});

it("requires correction instead of silently changing a count, amount or year", async () => {
  const query = "?amount=400k&children=100&year=14055";
  const { api, body, result } = draw(<NetGrossCalculator currentYear={1405} locale="en" />, query);
  await screen.findByText(t.badChildren);
  expect(screen.getByText(t.badYear)).toBeVisible();
  expect(api).not.toHaveBeenCalled();
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "1404" } });
  for (const invalid of ["1.2", "-1", "11", "100"]) {
    type(invalid, 1);
    expect(screen.getAllByRole("textbox")[1]).toHaveValue(invalid);
    expect(screen.getByRole("button", { name: t.compute })).toBeDisabled();
  }
  type("", 1);
  for (const invalid of ["8,5", "100000000001", "11.25"]) {
    type(invalid);
    expect(screen.getByRole("button", { name: t.compute })).toBeDisabled();
  }
  expect(location.search).toBe(query);
  expect(api).not.toHaveBeenCalled();
  type("۱۰۰٫۵");
  result(net);
  click(t.compute);
  await screen.findByTestId("calc-net");
  expect(body()).toMatchObject({ amount: 1005, year: 1404, allowances: { children: 0 } });
});

it.each(["en", "fa"] as const)("never rounds the currency input before calculating in %s", async (locale) => {
  const tc = locale === "en" ? en.calc : fa.calc;
  const { api, result, body } = draw(<FxCalculator locale={locale} />, "", locale);
  for (const invalid of ["12.99", "۱۲٫۵", "۱٬۲", "10000000000001"]) {
    type(invalid);
    expect(screen.getByText(tc.badForeign)).toBeVisible();
    expect(screen.getByRole("button", { name: tc.compute })).toBeDisabled();
  }
  expect(api).not.toHaveBeenCalled();
  expect(location.search).toBe("");
  radio(tc.fromToman);
  type("۱۲۰٬۰۰۰٫۵");
  result({ ...fx, amount: 3 });
  click(tc.compute);
  await screen.findByTestId("fx-result");
  expect(body()).toMatchObject({ amount: 1200005, direction: "from_irr" });
});

it("does not turn an invalid amount into a calculation or a broken shared link", async () => {
  const { api } = draw(<FxCalculator locale="en" />);
  await act(async () => {
    type("not an amount");
  });
  expect(screen.getByRole("button", { name: t.compute })).toBeDisabled();
  click(t.compute);
  expect(api).not.toHaveBeenCalled();
  expect(location.search).toBe("");
});

it("discloses the shared values, reports a failed clipboard request and confirms the next successful copy", async () => {
  const { result } = draw(<FxCalculator locale="en" />);
  const writeText = vi.fn().mockRejectedValueOnce(new Error("no clipboard")).mockResolvedValueOnce(undefined);
  const print = vi.fn();
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  vi.stubGlobal("print", print);
  type("2");
  result(fx);
  click(t.compute);
  await screen.findByTestId("fx-result");
  expect(screen.getByText(t.storedNothing)).toBeVisible();
  click(t.share);
  await screen.findByText(t.copyFailed);
  click(t.share);
  await waitFor(() => expect(screen.getByText(t.copied)).toBeVisible());
  expect(writeText).toHaveBeenLastCalledWith(location.href);
  expect(screen.queryByText(t.copyFailed)).toBeNull();
  click(t.print);
  expect(print).toHaveBeenCalledOnce();
});

it("does not relabel an earlier currency result when reversing the direction", async () => {
  const { api, result, body } = draw(<FxCalculator locale="en" />);
  type("2");
  result(fx);
  click(t.compute);
  await screen.findByText(fx.note);
  expect(api).toHaveBeenCalledOnce();
  expect(body()).toEqual({ amount: 2, pair: "USD/IRR", direction: "to_irr", kind: "market" });
  expect(screen.getByTestId("fx-result")).toHaveTextContent(t.tomanUnit);
  radio(t.fromToman);
  expect(screen.queryByTestId("fx-result")).toBeNull();
  radio(t.official);
  type("120k");
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "EUR/IRR" } });
  result({ ...fx, pair: "EUR/IRR", amount: 3 });
  click(t.compute);
  expect(await screen.findByTestId("fx-result")).toHaveTextContent("3 EUR");
  expect(body(1)).toEqual({ amount: 1200000, pair: "EUR/IRR", direction: "from_irr", kind: "official" });
});

it("uses the original shared currency inputs and never invents a rate after a failure", async () => {
  const { api, result, body } = draw(
    <FxCalculator locale="en" />,
    "?amount=50k&pair=EUR%2FIRR&direction=from_irr&kind=official",
  );
  result({ title: "No reference rate" }, 422);
  await screen.findByText("No reference rate");
  expect(api).toHaveBeenCalledOnce();
  expect(body()).toMatchObject({ amount: 500000, pair: "EUR/IRR", direction: "from_irr", kind: "official" });
  expect(screen.queryByTestId("fx-result")).toBeNull();
});

it("calculates historical and projected values once each, then clears both on edit", async () => {
  const { api, result, body } = draw(<RealValueCalculator currentMonth="1405-01" locale="en" />);
  type("100k");
  type("12.5", 1);
  type("۶", 2);
  result({ amount: 850000, note: "Historical values" });
  result({ amount: 1000000, real_value: 942809 });
  click(t.compute);
  await screen.findByTestId("real-value");
  expect(api.mock.calls.map(([url]) => url)).toEqual([
    "/api/bff/calculator/real-value",
    "/api/bff/calculator/future-value",
  ]);
  expect(body()).toEqual({ amount: 1000000, from_month: "1404-01", to_month: "1405-01" });
  expect(body(1)).toEqual({ amount: 1000000, annual_inflation_percent: 12.5, months: 6 });
  expect(screen.getByText(t.futureValue)).toBeVisible();
  expect(screen.getByText(t.futureValue).parentElement).toHaveTextContent("94,281");
  type("14", 1);
  expect(screen.queryByTestId("real-value")).toBeNull();
  expect(screen.queryByText(t.futureValue)).toBeNull();
});

it("shows purchasing power from the projection and identifies the actual index month used", async () => {
  const { result, body } = draw(<RealValueCalculator currentMonth="1405-09" locale="en" />);
  type("۱۰ میلیون");
  type("۴۰", 1);
  result({ amount: 115000000, to_month: "1405-09", to_month_used: "1405-08", fallback: true });
  result({ amount: 100000000, real_value: 71428571, months: 12, annual_inflation_percent: 40 });
  click(t.compute);
  await screen.findByTestId("real-value");
  expect(body(1)).toEqual({ amount: 100000000, annual_inflation_percent: 40, months: 12 });
  expect(screen.getByText(t.futureValue).parentElement).toHaveTextContent("7,142,857");
  expect(screen.getByText(t.futureValue).parentElement).not.toHaveTextContent("10,000,000");
  expect(screen.getByText(/Aban 1405/)).toHaveTextContent("Azar 1405");
});

it.each(["typed", "restored"])("preserves Persian percent, months and rial precision when %s", async (source) => {
  const query = source === "restored" ? "?amount=۸۵٬۰۰۰٫۵&inflation=۱۲٫۵&months=۶&from=۱۴۰۴-۰۱&to=۱۴۰۵-۰۹" : "";
  const { body, result, api } = draw(<RealValueCalculator currentMonth="1405-09" locale="fa" />, query, "fa");
  result({ amount: 900000 });
  result({ amount: 850005, real_value: 801392 });
  if (!query) {
    type("۸۵٬۰۰۰٫۵");
    type("۱۲٫۵", 1);
    type("۶", 2);
    click(fa.calc.compute);
  }
  await screen.findByTestId("real-value");
  expect(api).toHaveBeenCalledTimes(2);
  expect(body()).toMatchObject({ amount: 850005, from_month: "1404-01", to_month: "1405-09" });
  expect(body(1)).toEqual({ amount: 850005, annual_inflation_percent: 12.5, months: 6 });
  expect(screen.getByText(fa.calc.futureValue).parentElement).toHaveTextContent("۸۰٬۱۳۹");
});

it.each([
  ["1,5", "12.5", "6"],
  ["۱۰۰۰", "-4", "6"],
  ["۱۰۰۰", "3.1.5", "6"],
  ["۱۰۰۰", "500.1", "6"],
  ["۱۰۰۰", "10", "0"],
  ["۱۰۰۰", "10", "1.2"],
  ["۱۰۰۰", "10", "1200"],
])("keeps invalid inputs %s, %s, %s editable without publishing a different value", async (amount, rate, months) => {
  const { api, result, body } = draw(<RealValueCalculator currentMonth="1405-09" locale="en" />);
  type(amount);
  type(rate, 1);
  type(months, 2);
  expect(screen.getByRole("button", { name: t.compute })).toBeDisabled();
  expect(screen.getByRole("alert")).toBeVisible();
  click(t.compute);
  expect(api).not.toHaveBeenCalled();
  expect(location.search).toBe("");
  type("1000");
  type("0", 1);
  type("120", 2);
  result({ amount: 12000 });
  result({ amount: 10000, real_value: 10000 });
  click(t.compute);
  await screen.findByTestId("real-value");
  expect(body(1)).toMatchObject({ amount: 10000, annual_inflation_percent: 0, months: 120 });
  expect(screen.queryByRole("alert")).toBeNull();
});

it("keeps the valid historical result and shows the actual reason a projection is missing", async () => {
  const { result, body } = draw(
    <RealValueCalculator currentMonth="1405-01" locale="en" />,
    "?amount=10k&from=1403-01&to=1404-01&inflation=12&months=8",
  );
  result({ amount: 90000 });
  result({ title: "Invalid projection period" }, 422);
  expect(await screen.findByTestId("real-value")).toBeVisible();
  expect(body()).toMatchObject({ from_month: "1403-01", to_month: "1404-01" });
  expect(body(1)).toMatchObject({ annual_inflation_percent: 12, months: 8 });
  expect(screen.getByText("Invalid projection period")).toBeVisible();
  expect(screen.queryByText(t.futureValue)).toBeNull();
});

it("keeps a successful projection visible when there is no historical index for the chosen month", async () => {
  const { result } = draw(<RealValueCalculator currentMonth="1405-09" locale="en" />);
  type("10m");
  type("40", 1);
  result({ title: "No index for starting month" }, 404);
  result({ amount: 100000000, real_value: 71428571 });
  click(t.compute);
  await screen.findByText("No index for starting month");
  expect(screen.queryByTestId("real-value")).toBeNull();
  expect(screen.getByText(t.futureValue).parentElement).toHaveTextContent("7,142,857");
});
