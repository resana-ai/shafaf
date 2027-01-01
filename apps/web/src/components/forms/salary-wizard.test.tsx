import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { SalaryWizard } from "./salary-wizard";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
afterEach(() => vi.unstubAllGlobals());

const question = {
  code: "unit-confirmation-required",
  question: "unit",
  candidates: [
    { amount: 5400000000, currency: "IRR", label: "as_entered" },
    { amount: 540000000, currency: "IRR", label: "if_toman_was_rial" },
  ],
};
const accepted = { id: "private", access: { unlock_until: "2030-01-01" } };
const role = { id: "r", slug: "product-designer", label: "Product designer" };
function show(locale: "fa" | "en" = "en", initial: typeof role | null = role) {
  const requests = vi.fn();
  vi.stubGlobal("fetch", requests);
  const t = locale === "fa" ? fa : en;
  const locations = [
    { id: "city:tehran", name_en: "Tehran", name_fa: "تهران" },
    { id: "remote_international", name_en: "International", name_fa: "بین‌المللی" },
  ];
  const { container } = render(
    <NextIntlClientProvider locale={locale} messages={t} timeZone="Asia/Tehran">
      <SalaryWizard locale={locale} locations={locations} initialRole={initial} />
    </NextIntlClientProvider>,
  );
  const form = container.querySelector("form")!;
  function respond(payload: unknown, status = 200) {
    requests.mockResolvedValueOnce(Response.json(payload, { status }));
  }
  function body(index: number) {
    return JSON.parse(requests.mock.calls[index]![1].body);
  }
  return { requests, t, body, form, respond };
}

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const click = (name: string | RegExp) => fireEvent.click(button(name));
const change = (node: Element, value: string) => fireEvent.change(node, { target: { value } });
const amount = (value: string, name = en.form.net) => change(screen.getByRole("textbox", { name }), value);
const radio = (name: string) => fireEvent.click(screen.getByRole("radio", { name }));

it("a changed market check at final submission reopens unit review and requires a fresh decision", async () => {
  const { requests, respond, body, form } = show();
  click(en.common.next);
  amount("۵۴٬۰۰۰٬۰۰۰");
  respond({ ok: true, warnings: [] });
  click(en.common.next);
  await screen.findByRole("button", { name: en.common.submit });
  respond({ ...question, title: "Confirm your unit" }, 422);
  click(en.common.submit);
  await screen.findByText(en.form.q.unit);
  expect(button(en.common.submit)).toBeDisabled();
  fireEvent.submit(form);
  expect(requests).toHaveBeenCalledTimes(2);
  click(en.form.unitIsRight);
  respond(accepted);
  click(en.common.submit);
  await screen.findByTestId("salary-accepted");
  expect(requests.mock.calls.map(([url]) => url)).toEqual([
    "/api/bff/salary-submissions/preflight",
    "/api/bff/salary-submissions",
    "/api/bff/salary-submissions",
  ]);
  expect(body(1)).toMatchObject({ unit_confirmed: false, base_net: { amount: 540000000, currency: "IRR" } });
  expect(body(2)).toEqual({ ...body(1), unit_confirmed: true });
  expect(screen.getByRole("link", { name: "See the full figures" })).toHaveAttribute(
    "href",
    expect.stringContaining("product-designer"),
  );
});

it("checks adjusted digits and does not reuse the unit decision across edits", async () => {
  const { respond, body } = show();
  click(en.common.next);
  amount("540000000");
  respond({ ok: false, warnings: [question] });
  click(en.common.next);
  await screen.findByText(en.form.q.unit);
  click(/^I entered rials/);
  respond({ ok: false, warnings: [question] });
  click(en.common.next);
  await screen.findByText(en.form.q.unit);
  expect(body(1).base_net.amount).toBe(540000000);
  click(en.form.unitIsRight);
  expect(button(en.common.submit)).toBeEnabled();
  click(en.form.back);
  amount("62000000");
  respond({ ok: false, warnings: [question] });
  click(en.common.next);
  await screen.findByText(en.form.q.unit);
  expect(body(2).unit_confirmed).toBe(false);
  expect(button(en.common.submit)).toBeDisabled();
});

it.each([
  ["monthly", "540000001", 5_400_000_010, 540_000_001, "54,000,000.1"],
  ["annual", "6480000001", 5_400_000_001, 6_480_000_001, "648,000,000.1"],
  ["hourly", "3000001", 5_700_001_900, 3_000_001, "300,000.1"],
] as const)(
  "applies a unit suggestion to the original %s pay, not a monthly estimate",
  async (period, input, monthly, correct, label) => {
    const { respond, body } = show();
    click(en.common.next);
    if (period === "hourly") radio(en.form.hourlyPay);
    radio(en.form[period]);
    amount(input);
    fireEvent.click(screen.getByText(en.form.more));
    change(screen.getByLabelText(en.form.bonus, { exact: false }), "4500000");
    const candidates = [
      { amount: monthly, currency: "IRR", label: "as_entered" },
      { amount: Math.floor(monthly / 10), currency: "IRR", label: "if_toman_was_rial" },
    ];
    respond({ warnings: [{ ...question, candidates }] });
    click(en.common.next);
    const suggestion = await screen.findByRole("button", { name: /^I entered rials/ });
    expect(suggestion).toHaveTextContent(label);
    expect(screen.getByText(en.form[period])).toBeVisible();
    fireEvent.click(suggestion);
    expect(screen.getByRole("radio", { name: en.form[period] })).toBeChecked();
    respond({ warnings: [] });
    click(en.common.next);
    await screen.findByRole("button", { name: en.common.submit });
    expect(body(1)).toMatchObject({
      base_net: { currency: "IRR", amount: correct },
      bonus_annual: { currency: "IRR", amount: 45000000 },
      pay_period: period,
      unit_confirmed: false,
    });
    respond(accepted);
    click(en.common.submit);
    await screen.findByTestId("salary-accepted");
    expect(body(2)).toEqual(body(1));
  },
);

it("checks a changed amount before applying the latest hourly suggestion in Persian", async () => {
  const { respond, body, t } = show("fa");
  click(t.common.next);
  radio(t.form.partTime);
  fireEvent.click(
    within(screen.getByRole("radiogroup", { name: t.form.payPeriod })).getByRole("radio", { name: t.form.hourly }),
  );
  radio(t.form.rial);
  amount("۳۰۰۰۰۰۰۰", t.form.net);
  respond({
    warnings: [
      {
        ...question,
        candidates: [
          { amount: 5700000000, currency: "IRR", label: "as_entered" },
          { amount: 570000000, currency: "IRR", label: "if_toman_was_rial" },
        ],
      },
    ],
  });
  click(t.common.next);
  await screen.findByRole("button", { name: /^ریال وارد/ });
  click(t.form.back);
  amount("۲۵۰۰۰۰", t.form.net);
  respond({
    warnings: [
      {
        ...question,
        candidates: [
          { amount: 47500000, currency: "IRR", label: "as_entered" },
          { amount: 475000000, currency: "IRR", label: "if_rial_was_toman" },
        ],
      },
    ],
  });
  click(t.common.next);
  const current = await screen.findByRole("button", { name: /^تومان منظورم/ });
  expect(current).toHaveTextContent("۲۵۰٬۰۰۰");
  expect(screen.queryByRole("button", { name: /^ریال وارد/ })).toBeNull();
  fireEvent.click(current);
  respond({ warnings: [] });
  click(t.common.next);
  await screen.findByRole("button", { name: t.common.submit });
  expect(body(2)).toMatchObject({
    base_net: { amount: 2500000, currency: "IRR" },
    entered_unit: "rial",
    pay_period: "hourly",
    unit_confirmed: false,
  });
});

it.each([
  ["monthly", "if_annual", "annual", 5400000000, 450000000, /^It is annual/],
  ["annual", "if_monthly", "monthly", 450000000, 5400000000, /^It is monthly/],
] as const)(
  "preserves the typed %s figure when only the period changes",
  async (start, label, end, original, candidate, action) => {
    const { respond, body } = show();
    click(en.common.next);
    radio(en.form[start]);
    amount("۵۴۰ میلیون");
    const candidates = [
      { amount: original, currency: "IRR", label: "as_entered" },
      { amount: candidate, currency: "IRR", label },
    ];
    respond({ warnings: [{ ...question, question: "period", candidates }] });
    click(en.common.next);
    fireEvent.click(await screen.findByRole("button", { name: action }));
    expect(screen.getByRole("radio", { name: en.form[end] })).toBeChecked();
    respond({ warnings: [] });
    click(en.common.next);
    await screen.findByRole("button", { name: en.common.submit });
    expect(body(1)).toEqual({ ...body(0), pay_period: end });
  },
);

it("holds the payload while the check runs, then surfaces field errors and lets the writer repair them", async () => {
  const { requests, form, body, respond } = show();
  click(en.common.next);
  click(en.common.next);
  expect(screen.getByText(en.form.atLeastOne)).toBeVisible();
  amount("70m");
  radio(en.form.hourly);
  click(en.common.next);
  expect(screen.getByText(en.form.hourlyNeeds)).toBeVisible();
  radio(en.form.monthly);
  click(en.form.gross);
  radio(en.form.rial);
  fireEvent.click(screen.getByText(en.form.more));
  const bonus = screen.getByRole("textbox", { name: /bonus/i });
  change(bonus, "none");
  click(en.common.next);
  expect(screen.getByText(en.me.badAmount)).toBeVisible();
  change(bonus, "8000000");
  radio(en.form.never);
  expect(requests).not.toHaveBeenCalled();
  let finish!: (result: Response) => void;
  requests.mockImplementationOnce(
    () =>
      new Promise<Response>((resolve) => {
        finish = resolve;
      }),
  );
  click(en.common.next);
  expect(screen.getByRole("textbox", { name: en.form.gross })).toBeDisabled();
  fireEvent.submit(form);
  expect(requests).toHaveBeenCalledTimes(1);
  finish(Response.json({ errors: [{ loc: ["body", "base_gross"], msg: "Check the base amount" }] }, { status: 422 }));
  await screen.findByText("Check the base amount");
  amount("700m", en.form.gross);
  respond({ warnings: [] });
  click(en.common.next);
  await screen.findByText(en.common.submit);
  expect(body(1)).toMatchObject({
    entered_unit: "rial",
    base_gross: { currency: "IRR", amount: 700000000 },
    pay_delay: "never",
    bonus_annual: { currency: "IRR", amount: 8000000 },
  });
  expect(body(1)).not.toHaveProperty("base_net");
});

it("keeps international entries in USD minor units and allows retry after a lost response", async () => {
  const { requests, body, respond, t } = show("fa");
  change(screen.getByRole("combobox", { name: new RegExp(t.form.location) }), "remote_international");
  click(t.common.next);
  expect(screen.queryByText(t.form.toman)).not.toBeInTheDocument();
  amount("۲۲۰۰", t.form.net);
  respond({ warnings: [] });
  click(t.common.next);
  await screen.findByText("۲٬۲۰۰ USD");
  expect(body(0)).toMatchObject({ base_net: { currency: "USD", amount: 220000 }, entered_unit: "usd" });
  requests.mockRejectedValueOnce(new Error("offline"));
  click(t.common.submit);
  await screen.findByText(t.common.failed);
  respond(accepted);
  click(t.common.submit);
  await screen.findByTestId("salary-accepted");
  const receipt = requests.mock.calls[1]![1].headers["Idempotency-Key"];
  expect(receipt).toBeTruthy();
  expect(requests.mock.calls[2]![1].headers["Idempotency-Key"]).toBe(receipt);
});

it.each(["en", "fa"] as const)("keeps international cents from preview to submission in %s", async (locale) => {
  const { requests, body, respond, t } = show(locale);
  change(screen.getByRole("combobox", { name: new RegExp(t.form.location) }), "remote_international");
  click(t.common.next);
  amount(locale === "fa" ? "۲٬۲۰۰٫۵۵" : "2,200.55", t.form.net);
  fireEvent.click(screen.getByText(t.form.more));
  const bonus = screen.getByLabelText(t.form.bonus, { exact: false });
  change(bonus, "12.345");
  click(t.common.next);
  expect(screen.getByText(t.me.badAmount)).toBeVisible();
  expect(requests).not.toHaveBeenCalled();
  change(bonus, "۱۲٫۰۹");
  respond({ warnings: [] });
  click(t.common.next);
  expect(await screen.findByText(locale === "fa" ? "۲٬۲۰۰٫۵۵ USD" : "2,200.55 USD")).toBeVisible();
  expect(screen.getByText(locale === "fa" ? "۱۲٫۰۹ USD" : "12.09 USD")).toBeVisible();
  expect(body(0)).toMatchObject({
    base_net: { currency: "USD", amount: 220055 },
    bonus_annual: { currency: "USD", amount: 1209 },
  });
  respond(accepted);
  click(t.common.submit);
  await screen.findByTestId("salary-accepted");
  expect(body(1)).toEqual(body(0));
});

it.each(["en", "fa"] as const)("keeps separate pay drafts when switching countries in %s", async (locale) => {
  const { requests, respond, body, t } = show(locale);
  const choose = (location: string) => {
    change(screen.getByRole("combobox", { name: new RegExp(t.form.location) }), location);
    click(t.common.next);
  };
  const bonus = () => screen.getByLabelText(t.form.bonus, { exact: false });
  choose("city:tehran");
  radio(t.form.annual);
  radio(t.form.rial);
  click(t.form.gross);
  amount("7200000000", t.form.gross);
  fireEvent.click(screen.getByText(t.form.more));
  change(bonus(), "10000000");
  click(t.common.back);
  choose("remote_international");
  expect(screen.getByRole("textbox", { name: t.form.net })).toHaveValue("");
  expect(screen.getByRole("radio", { name: t.form.monthly })).toBeChecked();
  expect(screen.getByText("USD")).toBeVisible();
  expect(bonus()).toHaveValue("");
  click(t.common.next);
  expect(requests).not.toHaveBeenCalled();
  amount("۹۸۷٫۶۵", t.form.net);
  click(t.common.back);
  choose("city:tehran");
  expect(screen.getByRole("radio", { name: t.form.rial })).toBeChecked();
  expect(screen.getByRole("radio", { name: t.form.annual })).toBeChecked();
  respond({ warnings: [] });
  click(t.common.next);
  await screen.findByRole("button", { name: t.common.submit });
  expect(body(0)).toMatchObject({
    location: "city:tehran",
    pay_period: "annual",
    base_gross: { currency: "IRR", amount: 7200000000 },
    bonus_annual: { currency: "IRR", amount: 10000000 },
  });
  click(t.common.back);
  click(t.common.back);
  choose("remote_international");
  respond({ warnings: [] });
  click(t.common.next);
  await screen.findByRole("button", { name: t.common.submit });
  expect(body(1)).toMatchObject({
    location: "remote_international",
    pay_period: "monthly",
    base_net: { currency: "USD", amount: 98765 },
  });
  expect(body(1)).not.toHaveProperty("bonus_annual");
  expect(body(1)).not.toHaveProperty("base_gross");
  respond(accepted);
  click(t.common.submit);
  await screen.findByTestId("salary-accepted");
  expect(body(2)).toEqual(body(1));
});

it("does not present a misplaced separator as a different pay amount", async () => {
  const { requests, respond, body } = show();
  click(en.common.next);
  amount("۴۲،۵ میلیون");
  click(en.common.next);
  expect(requests).not.toHaveBeenCalled();
  expect(screen.getByText(en.me.badAmount)).toBeVisible();
  amount("۴۲٫۵ میلیون");
  respond({ warnings: [] });
  click(en.common.next);
  await screen.findByRole("button", { name: en.common.submit });
  expect(body(0).base_net).toEqual({ currency: "IRR", amount: 425000000 });
});

it("stops on missing role and returns to the role picker if the role was retired before preview", async () => {
  const { requests, respond } = show();
  click(en.common.next);
  amount("60m");
  respond({ warnings: [{ code: "role-not-found", question: "role" }] });
  click(en.common.next);
  await waitFor(() => expect(screen.getByText(en.form.rolePlaceholder)).toBeVisible());
  click(en.common.next);
  expect(requests).toHaveBeenCalledTimes(1);
});
