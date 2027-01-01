import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import type { OwnItem } from "@/lib/types";
import { ContributionList } from "./contribution-list";

const refresh = vi.fn();
vi.mock("next/navigation", async (original) => ({ ...(await original<object>()), useRouter: () => ({ refresh }) }));
afterEach(() => {
  vi.unstubAllGlobals();
  refresh.mockClear();
});

const RATINGS = {
  overall: 4,
  work_life: 4,
  management: 3,
  growth: 4,
  pay_fairness: 3,
  pay_timeliness: 5,
  job_security: 4,
};
const salary: OwnItem = {
  id: "sub_1",
  kind: "salary",
  status: "accepted",
  version: 3,
  edit_until: "2999-01-01T00:00:00Z",
  entered_unit: "toman",
  entered_pay_period: "monthly",
  base_net: { amount: 450_000_000, currency: "IRR" },
  benefits: { meal: true },
  pay_delay: "never",
};
const review: OwnItem = {
  id: "rev_1",
  kind: "review",
  status: "published",
  version: 2,
  pros: "p".repeat(40),
  cons: "c".repeat(40),
  advice: null,
  ratings: RATINGS,
  waiting_edit: { pros: "n".repeat(40) },
};
const interview: OwnItem = {
  id: "int_local",
  kind: "interview",
  status: "pending_moderation",
  version: 3,
  can_edit: true,
  can_delete: true,
  description: "We paired on a support request.",
  questions: ["How would you help?\nWhat comes next?"],
  difficulty: 3,
  experience_rating: 4,
  outcome: "no_offer",
};

function show(item: OwnItem, answer: () => Response | Promise<Response>) {
  const asked = vi.fn(async (_url: string, _init?: RequestInit) => answer());
  vi.stubGlobal("fetch", asked);
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <ContributionList add="/contribute/salary" items={[item]} locale="en" />
    </NextIntlClientProvider>,
  );
  return () =>
    asked.mock.calls.map(([url, init]) => ({
      url,
      method: init?.method,
      match: new Headers(init?.headers).get("If-Match"),
      body: init?.body ? JSON.parse(String(init.body)) : null,
    }));
}

it("edits the selected interview once with its original version and only the changed fields", async () => {
  const pending = Promise.withResolvers<Response>();
  const sent = show(interview, () => pending.promise);
  expect(screen.getByText(interview.description!)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: en.me.editInterview }));
  const dialog = within(screen.getByRole("dialog"));
  const save = dialog.getByRole("button", { name: en.common.save });
  expect(save).toBeDisabled();
  const existing = dialog.getByRole("textbox", { name: en.form.questions + " 1" });
  expect(existing).toHaveValue(interview.questions![0]);
  expect(existing).toHaveAttribute("maxlength", "600");
  const desc = dialog.getByDisplayValue(interview.description!);
  const corrected = "We discussed how to resolve a late delivery.";
  fireEvent.change(desc, { target: { value: corrected } });
  fireEvent.click(
    within(dialog.getByRole("radiogroup", { name: en.company.difficulty })).getByRole("radio", { name: "5" }),
  );
  fireEvent.click(save);
  expect(desc).toBeDisabled();
  fireEvent.click(save);
  expect(sent()).toEqual([
    {
      url: "/api/bff/interviews/int_local",
      method: "PATCH",
      match: '"3"',
      body: { description: corrected, difficulty: 5 },
    },
  ]);
  pending.resolve(Response.json({ version: 4 }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(refresh).toHaveBeenCalledOnce();
});

it("preserves the interview draft after a stale write, refreshing the list without an automatic retry", async () => {
  const sent = show(interview, () => Response.json({ status: 412 }, { status: 412 }));
  fireEvent.click(screen.getByRole("button", { name: en.me.editInterview }));
  const dialog = within(screen.getByRole("dialog"));
  fireEvent.click(dialog.getByRole("button", { name: en.form.addQuestion }));
  const question = dialog.getByRole("textbox", { name: en.form.questions + " 2" });
  fireEvent.change(question, { target: { value: "How" } });
  const save = dialog.getByRole("button", { name: en.common.save });
  fireEvent.click(save);
  expect(question).toHaveAttribute("aria-invalid", "true");
  expect(sent()).toHaveLength(0);
  const added = "How would you follow up?";
  fireEvent.change(question, { target: { value: added } });
  fireEvent.click(save);
  expect(await dialog.findByRole("alert")).toHaveTextContent(en.me.changedInterview);
  expect(question).toHaveValue(added);
  expect(save).toBeDisabled();
  fireEvent.submit(save.closest("form")!);
  expect(sent().map((item) => item.body)).toEqual([{ questions: [...interview.questions!, added] }]);
  expect(refresh).toHaveBeenCalledOnce();
});

it("distinguishes an interview by its first question and offers no writes to read-only viewers", () => {
  const sent = show(
    { ...interview, description: "", questions: ["What would you change?"], can_edit: false, can_delete: false },
    () => new Response(),
  );
  expect(screen.getByText("What would you change?")).toBeVisible();
  expect(screen.queryByRole("button")).toBeNull();
  expect(sent()).toHaveLength(0);
});

it("sends the new amount in the entered unit and keeps what was left empty", async () => {
  const sent = show(salary, () => Response.json({}));
  await userEvent.click(screen.getByRole("button", { name: en.me.editSalary }));
  await userEvent.type(screen.getByLabelText(new RegExp(en.me.newNet)), "abc");
  await userEvent.click(screen.getByRole("button", { name: en.common.save }));
  expect(screen.getByText(en.me.badAmount)).toBeInTheDocument();
  expect(sent()).toHaveLength(0);
  await userEvent.clear(screen.getByLabelText(new RegExp(en.me.newNet)));
  await userEvent.type(screen.getByLabelText(new RegExp(en.me.newNet)), "50,000,000");
  await userEvent.click(screen.getByLabelText(en.form.benefit.transport));
  await userEvent.click(screen.getByRole("button", { name: en.common.save }));
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(sent()).toEqual([
    {
      url: "/api/bff/me/contributions/sub_1",
      method: "PATCH",
      match: '"3"',
      body: {
        base_net: { amount: 500_000_000, currency: "IRR" },
        benefits: { meal: true, transport: true },
        pay_delay: "never",
        unit_confirmed: false,
      },
    },
  ]);
});

it.each(["USD", "EUR"])("keeps %s cents in a salary, bonus and subsequent edit", async (currency) => {
  const item: OwnItem = {
    ...salary,
    entered_unit: "usd",
    entered_pay_period: "hourly",
    base_net: { currency, amount: 222395 },
    bonus_annual: { currency, amount: 10009 },
  };
  const sent = show(item, () => Response.json({}));
  expect(screen.getByTestId("contribution-salary")).toHaveTextContent("2,223.95 " + currency);
  await userEvent.click(screen.getByRole("button", { name: en.me.editSalary }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/Monthly.*2,223.95/)).toHaveTextContent(currency);
  expect(dialog.getByText(/Annual.*100.09/)).toHaveTextContent(currency);
  const net = dialog.getByLabelText(new RegExp(en.me.newNet));
  fireEvent.change(net, { target: { value: "12.345" } });
  await userEvent.click(dialog.getByRole("button", { name: en.common.save }));
  expect(sent()).toHaveLength(0);
  fireEvent.change(net, { target: { value: "۱۲٫۵۵" } });
  fireEvent.change(dialog.getByLabelText(en.form.bonus, { exact: false }), { target: { value: "250.75" } });
  await userEvent.click(dialog.getByRole("button", { name: en.common.save }));
  await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
  expect(sent()[0]?.body).toMatchObject({
    base_net: { currency, amount: 1255 },
    bonus_annual: { currency, amount: 25075 },
  });
});

it("asks for a new unit check if the amount changes after an edit warning", async () => {
  const sent = show(salary, () =>
    Response.json({ title: "Check the unit", code: "unit-confirmation-required" }, { status: 422 }),
  );
  await userEvent.click(screen.getByRole("button", { name: en.me.editSalary }));
  const net = screen.getByLabelText(new RegExp(en.me.newNet));
  fireEvent.change(net, { target: { value: "5" } });
  await userEvent.click(screen.getByRole("button", { name: en.common.save }));
  await screen.findByRole("button", { name: en.form.unitIsRight });
  fireEvent.change(net, { target: { value: "50000000" } });
  expect(screen.queryByRole("button", { name: en.form.unitIsRight })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: en.common.save }));
  await screen.findByRole("button", { name: en.form.unitIsRight });
  expect(sent().map((one) => one.body.unit_confirmed)).toEqual([false, false]);
  expect(sent()[1]?.body.base_net.amount).toBe(500000000);
});

it("asks about an unclear unit and sends the figure again only after a yes", async () => {
  let first = true;
  const sent = show(salary, () => {
    if (!first) return Response.json({});
    first = false;
    return Response.json(
      {
        type: "https://x/problems/unit-confirmation-required",
        title: "unclear",
        status: 422,
        code: "unit-confirmation-required",
      },
      { status: 422 },
    );
  });
  await userEvent.click(screen.getByRole("button", { name: en.me.editSalary }));
  await userEvent.type(screen.getByLabelText(new RegExp(en.me.newNet)), "5");
  await userEvent.click(screen.getByRole("button", { name: en.common.save }));
  await userEvent.click(await screen.findByRole("button", { name: en.form.unitIsRight }));
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(sent().map((one) => one.body.unit_confirmed)).toEqual([false, true]);
});

it("edits every part of a review in its own field, starting from the edit that still waits", async () => {
  const sent = show(review, () => Response.json({}));
  await userEvent.click(screen.getByRole("button", { name: en.me.edit }));
  const pros = screen.getByLabelText(new RegExp(en.company.pros));
  expect(pros).toHaveValue("n".repeat(40));
  await userEvent.clear(pros);
  await userEvent.click(screen.getByRole("button", { name: en.common.save }));
  expect(sent()).toHaveLength(0);
  await userEvent.type(pros, "A calm team and clear goals every week.");
  await userEvent.click(screen.getByRole("button", { name: en.common.save }));
  await waitFor(() => expect(refresh).toHaveBeenCalled());
  expect(sent()[0]?.body).toEqual({
    pros: "A calm team and clear goals every week.",
    cons: review.cons,
    advice: "",
    ratings: RATINGS,
  });
});

it("offers no salary edit after the 30 days", () => {
  show({ ...salary, edit_until: "2020-01-01T00:00:00Z" }, () => Response.json({}));
  expect(screen.queryByRole("button", { name: en.me.editSalary })).toBeNull();
});

const removed: OwnItem = { ...review, status: "removed", case_id: "case_review", can_appeal: true };
const openAppeal = async () => {
  await userEvent.click(screen.getByRole("button", { name: en.me.appeal }));
  const dialog = within(await screen.findByRole("dialog"));
  const field = dialog.getByRole("textbox");
  const submit = dialog.getByRole("button", { name: en.common.submit });
  expect(submit).toBeDisabled();
  fireEvent.change(field, { target: { value: "  Please recheck the updated role.  " } });
  return { dialog, field, submit };
};

it("keeps an appeal error inside its dialog, then blocks double submits and shows the receipt immediately", async () => {
  const pending = Promise.withResolvers<Response>();
  let first = true;
  const sent = show(removed, () => {
    if (!first) return pending.promise;
    first = false;
    return Response.json({ title: "Temporarily unavailable" }, { status: 503 });
  });
  const { dialog, field, submit } = await openAppeal();
  fireEvent.click(submit);
  expect(await dialog.findByText("Temporarily unavailable")).toBeVisible();
  expect(field).toHaveValue("  Please recheck the updated role.  ");
  fireEvent.click(submit);
  expect(submit).toBeDisabled();
  expect(field).toBeDisabled();
  fireEvent.click(submit);
  expect(sent()).toHaveLength(2);
  pending.resolve(Response.json({ status: "open" }, { status: 201 }));
  await screen.findByText(en.me.appealPending);
  expect(sent()[1]).toMatchObject({
    url: "/api/bff/appeals",
    method: "POST",
    body: { case_id: "case_review", explanation: "Please recheck the updated role." },
  });
  expect(screen.queryByRole("button", { name: en.me.appeal })).toBeNull();
  expect(refresh).toHaveBeenCalledOnce();
});

it.each([false, true])("honours a server-side appeal restriction on reload, pending=%s", (pending) => {
  const sent = show({ ...removed, can_appeal: false, appeal_pending: pending }, () => new Response());
  expect(screen.queryByRole("button", { name: en.me.appeal })).toBeNull();
  expect(Boolean(screen.queryByText(en.me.appealPending))).toBe(pending);
  expect(sent()).toHaveLength(0);
});

it("refreshes a decision that changed elsewhere and never treats a 409 as success", async () => {
  const sent = show(removed, () => Response.json({ title: "Appeal window closed" }, { status: 409 }));
  const { dialog, submit } = await openAppeal();
  fireEvent.click(submit);
  expect(await dialog.findByText("Appeal window closed")).toBeVisible();
  expect(submit).toBeDisabled();
  expect(screen.queryByText(en.me.appealPending)).toBeNull();
  expect(refresh).toHaveBeenCalledOnce();
  expect(sent()).toHaveLength(1);
});

it("withdraws only the selected contribution after a receipt and keeps failure details in the confirmation", async () => {
  const pending = Promise.withResolvers<Response>();
  let first = true;
  const sent = show(review, () => {
    if (!first) return pending.promise;
    first = false;
    return Response.json({ title: "Unable to withdraw" }, { status: 503 });
  });
  await userEvent.click(screen.getByRole("button", { name: en.common.delete }));
  const dialog = within(await screen.findByRole("alertdialog"));
  const confirm = dialog.getByRole("button", { name: en.common.delete });
  expect(sent()).toHaveLength(0);
  fireEvent.click(confirm);
  expect(await dialog.findByText("Unable to withdraw")).toBeVisible();
  fireEvent.click(confirm);
  expect(confirm).toBeDisabled();
  fireEvent.click(confirm);
  expect(sent()).toHaveLength(2);
  pending.resolve(new Response(null, { status: 204 }));
  await screen.findByText(en.me.noContributions);
  expect(sent()[1]).toMatchObject({ method: "DELETE", url: "/api/bff/me/contributions/rev_1" });
  expect(refresh).toHaveBeenCalledOnce();
});
