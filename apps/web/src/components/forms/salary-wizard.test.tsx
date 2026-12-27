import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  await screen.findByText(/USD/);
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
