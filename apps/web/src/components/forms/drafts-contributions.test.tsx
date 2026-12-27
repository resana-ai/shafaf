import type { ReactElement } from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { ClaimForm } from "@/components/employer/claim-form";
import { SuggestCompany } from "./suggest-company";
import { VerifySection } from "./verify-section";
import { parseTarget, TakedownForm } from "./takedown-form";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
afterEach(() => vi.unstubAllGlobals());

// Exercise the real client with isolated response bodies. Never contact an address or upload a real file.
function view(element: ReactElement, locale: "en" | "fa" = "en") {
  const api = vi.fn();
  vi.stubGlobal("fetch", api);
  const { container } = render(
    <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : fa} timeZone="Asia/Tehran">
      {element}
    </NextIntlClientProvider>,
  );
  const reply = (data: unknown, status = 200) => api.mockResolvedValueOnce(Response.json(data, { status }));
  const body = (index: number) => JSON.parse(api.mock.calls[index]![1].body);
  return { api, container, body, reply };
}
function edit(input: Element, value: string) {
  fireEvent.change(input, { target: { value } });
}
const field = (name: RegExp) => screen.getByRole("textbox", { name });
const button = (name: string) => screen.getByRole("button", { name });
const click = (name: string) => fireEvent.click(button(name));
function enterDigits(value: string) {
  const group = screen.getByRole("group", { name: "6-digit code" });
  fireEvent.paste(within(group).getAllByRole("textbox")[0]!, { clipboardData: { getData: () => value } });
}

it("a denied work address stays editable and confirmation uses all six localized digits", async () => {
  const { reply, body, api } = view(<VerifySection submissionId="s5" locale="en" />);
  expect(button(en.form.sendCode)).toBeDisabled();
  const email = field(/Work email/);
  edit(email, "alex@example.test");
  reply({ title: "Use the work address instead" }, 422);
  click(en.form.sendCode);
  await screen.findByText("Use the work address instead");
  edit(email, "alex@work.example.test");
  reply({ id: "v3" });
  click(en.form.sendCode);
  await screen.findByRole("group", { name: "6-digit code" });
  expect(email).toBeDisabled();
  expect(body(1)).toEqual({ method: "work_email", email: "alex@work.example.test" });
  reply({ title: "Recheck your code" }, 422);
  enterDigits("۱۲۳۴۵۶");
  await screen.findByText("Recheck your code");
  reply({ status: "verified" });
  enterDigits("۲۳۴۵۶۷");
  await screen.findByText(en.form.verified);
  expect(body(2)).toEqual({ code: "123456" });
  expect(body(3)).toEqual({ code: "234567" });
  expect(api.mock.calls[3]![0]).toBe("/api/bff/salary-submissions/s5/verifications/v3/confirm");
  expect(screen.queryByRole("group")).not.toBeInTheDocument();
});

it("shows a failed payslip upload, permits a retry, and never falls back to work email", async () => {
  const { reply, api, container } = view(<VerifySection submissionId="s5" locale="fa" />, "fa");
  const file = container.querySelector('input[type="file"]')!;
  const document = new File(["synthetic"], "document.pdf", { type: "application/pdf" });
  reply({ title: "Unreadable file" }, 422);
  fireEvent.change(file, { target: { files: [document] } });
  await screen.findByText("Unreadable file");
  reply({ status: "verified" });
  fireEvent.change(file, { target: { files: [document] } });
  await screen.findByText(fa.form.verified);
  const payload = api.mock.calls[1]![1].body as FormData;
  expect(payload.get("method")).toBe("payslip");
  expect((payload.get("file") as File).name).toBe(document.name);
  expect(payload.has("email")).toBe(false);
});

it.each([
  ["rev_abcdef", "review"],
  ["int_abcdef", "interview"],
  ["rsp_abcdef", "response"],
])("retains a content reference from a pasted link with %s", (id, type) => {
  expect(parseTarget("https://example.test/page/#" + id)).toEqual({ id, type });
  expect(parseTarget("")).toBeNull();
});

it("requires a valid target, keeps the statement on contact rejection, then follows the new receipt privately", async () => {
  const { reply, api, body } = view(<TakedownForm />);
  const statement = "Please examine the personal information in paragraph two.";
  expect(button(en.legal.sendCode)).toBeDisabled();
  edit(field(/Statement/), statement);
  edit(field(/E-mail for follow-up/), "support@example.test");
  click(en.legal.sendCode);
  expect(screen.getByText(en.legal.targetInvalid)).toBeVisible();
  expect(api).not.toHaveBeenCalled();
  edit(field(/Content link/), "https://local.test/page/rev_abc123");
  edit(field(/^Name/), "Sam");
  fireEvent.click(screen.getByRole("radio", { name: en.legal.company }));
  edit(screen.getByRole("combobox"), "other");
  reply({ title: "Try again later" }, 503);
  click(en.legal.sendCode);
  await screen.findByText("Try again later");
  expect(field(/Statement/)).toHaveValue(statement);
  reply({ challenge: "reply", expires_in: 900 });
  click(en.legal.sendCode);
  await screen.findByRole("group", { name: "6-digit code" });
  expect(body(1)).toEqual({ contact: "support@example.test" });
  expect(button(en.common.submit)).toBeDisabled();
  enterDigits("۱۲۳۴۵۶");
  reply({ title: "Please check this code" }, 422);
  click(en.common.submit);
  await screen.findByText("Please check this code");
  enterDigits("654321");
  reply({ id: "case-1", token: "tracking-reference" }, 201);
  click(en.common.submit);
  await screen.findByTestId("takedown-received");
  expect(body(3)).toMatchObject({
    target_type: "review",
    target_id: "rev_abc123",
    requester_type: "company",
    requester_name: "Sam",
    statement,
    challenge: "reply",
    code: "654321",
    legal_basis: "other",
  });
  expect(screen.getByTestId("takedown-token")).toHaveTextContent("tracking-reference");
  reply({ state: "closed", decision: "accepted" });
  click(en.legal.check);
  await screen.findByText("closed");
  expect(api.mock.calls[4]![0]).toBe("/api/bff/takedown-requests/case-1");
  expect(api.mock.calls[4]![1].headers["X-Requester-Token"]).toBe("tracking-reference");
});

it("clears the previous outcome after a subsequent status check fails", async () => {
  const { reply } = view(<TakedownForm />);
  edit(field(/^ID/), " case-2 ");
  edit(field(/Tracking code/), "local");
  reply({ state: "waiting" });
  click(en.legal.check);
  await screen.findByText("waiting");
  reply({ title: "Record unavailable" }, 404);
  click(en.legal.check);
  await screen.findByText("Record unavailable");
  expect(screen.queryByText("waiting")).not.toBeInTheDocument();
});

const company = { id: "c2", slug: "loom", label: "Loom" };
it("requires a selected company even when a work address has been entered", () => {
  const { api } = view(<ClaimForm locale="en" />);
  edit(field(/Work e-mail/), "owner@loom.example.test");
  click(en.common.submit);
  expect(screen.getByText(en.employer.pickCompany)).toBeVisible();
  expect(api).not.toHaveBeenCalled();
});

it.each([
  ["moderator", en.employer.claimModerator],
  ["evidence", en.employer.claimNeedsEvidence],
])("keeps %s review pending without giving management access", async (needs, expected) => {
  const { body, reply } = view(<ClaimForm locale="en" initialCompany={company} />);
  reply({ id: "c9", needs, status: "pending" });
  click(en.common.submit);
  await screen.findByTestId("claim-pending");
  expect(body(0)).toEqual({ company_id: "c2", email: null });
  expect(screen.getByTestId("claim-pending")).toHaveTextContent(expected);
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
});

it("waits for the employer's confirmation and retains the pending claim after a rejected code", async () => {
  const { api, body, reply } = view(<ClaimForm locale="en" initialCompany={company} />);
  const email = field(/Work e-mail/);
  edit(email, "a@example.test");
  reply({ errors: [{ loc: ["email"], msg: "Use the company domain" }] }, 422);
  click(en.common.submit);
  await screen.findByText("Use the company domain");
  edit(email, "a@loom.example.test");
  reply({ id: "c8", needs: "email_code", status: "pending" });
  click(en.common.submit);
  await screen.findByTestId("claim-pending");
  expect(body(1)).toEqual({ company_id: "c2", email: "a@loom.example.test" });
  enterDigits("۱۲۳۴۵۶");
  reply({ title: "Try a different code" }, 422);
  click(en.employer.confirm);
  await screen.findByText("Try a different code");
  enterDigits("654321");
  reply({ status: "approved" });
  click(en.employer.confirm);
  await screen.findByTestId("claim-approved");
  expect(api.mock.calls[3]![0]).toBe("/api/bff/employer/claims/c8/confirm");
  expect(body(3)).toEqual({ code: "654321" });
  expect(screen.getByRole("link")).toHaveAttribute("href", "/employer");
});

it("preserves the original company details after validation, then shows a pending suggestion", async () => {
  const { body, reply } = view(<SuggestCompany initialName="روشن" />);
  const fields = screen.getAllByRole("textbox");
  edit(fields[1]!, "Bright");
  edit(fields[2]!, "Qom");
  edit(fields[3]!, "bright.example.test");
  reply({ errors: [{ loc: ["name_fa"], msg: "Please use the full name" }] }, 422);
  click(en.common.submit);
  await screen.findByText("Please use the full name");
  edit(fields[0]!, "روشن گستر");
  reply({}, 201);
  click(en.common.submit);
  await screen.findByText(en.company.suggested);
  expect(body(1)).toEqual({ name_fa: "روشن گستر", name_en: "Bright", city: "Qom", website: "bright.example.test" });
});
