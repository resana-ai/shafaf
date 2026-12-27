import type { ReactElement } from "react";
import { UIProvider } from "@resana/ui/provider";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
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

function draw(view: ReactElement, search = "") {
  history.replaceState(null, "", "/en/calculator" + search);
  const api = vi.fn();
  vi.stubGlobal("fetch", api);
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="UTC">
      <UIProvider locale="en">{view}</UIProvider>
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
  result({ amount: 720000 });
  click(t.compute);
  await screen.findByTestId("real-value");
  expect(api.mock.calls.map(([url]) => url)).toEqual([
    "/api/bff/calculator/real-value",
    "/api/bff/calculator/future-value",
  ]);
  expect(body()).toEqual({ amount: 1000000, from_month: "1404-01", to_month: "1405-01" });
  expect(body(1)).toEqual({ amount: 1000000, annual_inflation_percent: 12.5, months: 6 });
  expect(screen.getByText(t.futureValue)).toBeVisible();
  type("14", 1);
  expect(screen.queryByTestId("real-value")).toBeNull();
  expect(screen.queryByText(t.futureValue)).toBeNull();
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
