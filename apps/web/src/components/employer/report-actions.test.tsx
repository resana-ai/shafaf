import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import { ReportActions } from "./report-actions";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
afterEach(() => vi.unstubAllGlobals());

const show = (unpaid: boolean) =>
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <ReportActions id="rpt_1" ready={false} unpaid={unpaid} />
    </NextIntlClientProvider>,
  );
const pay = () => screen.queryByRole("button", { name: en.employer.payReport });

it("offers to pay only while the report waits for payment, and goes to Core's payment page", async () => {
  const asked = vi.fn(async (_url: string, _init?: RequestInit) =>
    Response.json({ id: "pay_1", url: "https://core.test/checkout/pay_1" }),
  );
  const assign = vi.fn();
  vi.stubGlobal("fetch", asked);
  vi.stubGlobal("location", { assign });
  const { unmount } = show(false);
  expect(pay()).toBeNull();
  unmount();
  show(true);
  await userEvent.click(pay()!);
  await waitFor(() => expect(assign).toHaveBeenCalledWith("https://core.test/checkout/pay_1"));
  expect(asked.mock.calls[0]?.[0]).toBe("/api/bff/employer/benchmark-reports/rpt_1/checkout");
  expect(asked.mock.calls[0]?.[1]?.method).toBe("POST");
});

it("shows the reason when the payment cannot start", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({ title: "Payment is not available now", status: 503 }, { status: 503 })),
  );
  show(true);
  await userEvent.click(pay()!);
  expect(await screen.findByRole("alert")).toBeInTheDocument();
});
