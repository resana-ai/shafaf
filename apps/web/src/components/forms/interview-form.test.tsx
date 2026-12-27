import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { InterviewForm } from "./interview-form";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
const transport = vi.fn<typeof fetch>();
beforeEach(() => {
  transport.mockReset();
  vi.stubGlobal("fetch", transport);
});
afterEach(() => vi.unstubAllGlobals());
const post = (index: number) => JSON.parse(String(transport.mock.calls[index]![1]!.body));
const ok = {
  blocking: false,
  spans: [],
  masked_preview: "Prepared interview",
  needs_review: false,
  ai_available: false,
  rewrite: null,
};
const reply = (data: unknown, status = 200) => transport.mockResolvedValueOnce(Response.json(data, { status }));
const button = (name: string) => screen.getByRole("button", { name });
const consent = () => fireEvent.click(document.querySelector("#i-terms")!);
const consentAnon = () => fireEvent.click(document.querySelector("#i-anon")!);
const click = (name: string) => fireEvent.click(button(name));
const change = (field: HTMLElement, value: string) => fireEvent.change(field, { target: { value } });
const option = (name: string, value: string) =>
  fireEvent.click(document.querySelector(`input[name="${name}"][value="${value}"]`)!);

function show(locale: "en" | "fa" = "en", picked = true) {
  const messages = locale === "en" ? en : fa;
  const initialCompany = picked ? { id: "c_1", slug: "private-company", label: "Private company" } : null;
  render(
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
      <InterviewForm locale={locale} initialCompany={initialCompany} />
    </NextIntlClientProvider>,
  );
  return messages;
}

it.each(["fa", "en"] as const)("blocks preview without a chosen company in %s", (locale) => {
  const text = show(locale, false);
  click(text.form.preview);
  expect(screen.getByText(text.form.pickCompany)).toBeVisible();
  expect(transport).not.toHaveBeenCalled();
});

it("reviews only the entered text, forgets old consents, and locks the exact contents during submission", async () => {
  show();
  click(en.form.preview);
  expect(screen.getByText(en.form.stagesNeeded)).toBeVisible();
  const stage = screen.getByRole("checkbox", { name: en.company.stage.technical });
  fireEvent.click(stage);
  fireEvent.click(stage);
  fireEvent.click(stage);
  option("dur", "1-2w");
  option("diff", "4");
  option("out", "withdrew");
  option("sal", "hr");
  option("exr", "3");
  option("sal", "");
  option("exr", "");
  change(screen.getByLabelText(en.form.questions + " 1"), " First question ");
  click(en.form.addQuestion);
  change(screen.getByLabelText(en.form.questions + " 2"), "   ");
  change(document.querySelector("textarea")!, "Human summary");
  reply(ok);
  click(en.form.preview);
  expect(await screen.findByText(ok.masked_preview)).toBeVisible();
  expect(transport.mock.calls[0]![0]).toBe("/api/bff/reviews/preview");
  expect(post(0)).toEqual({
    pros: "Human summary",
    cons: "",
    advice: null,
    questions: ["First question"],
    rewrite: false,
  });
  const submit = () => button(en.common.submit);
  expect(submit()).toBeDisabled();
  consent();
  consentAnon();
  expect(submit()).toBeEnabled();
  click(en.common.back);
  change(screen.getByLabelText(en.form.questions + " 1"), "Revised");
  reply(ok);
  click(en.form.preview);
  await screen.findByText(ok.masked_preview);
  expect(submit()).toBeDisabled();
  consent();
  consentAnon();
  const request = Promise.withResolvers<Response>();
  transport.mockReturnValueOnce(request.promise);
  fireEvent.click(submit());
  await waitFor(() => expect(transport).toHaveBeenCalledTimes(3));
  expect(button(en.common.back)).toBeDisabled();
  expect(document.querySelector("#i-terms")).toBeDisabled();
  expect(document.querySelector("#i-anon")).toBeDisabled();
  expect(transport.mock.calls[2]![0]).toBe("/api/bff/companies/private-company/interviews");
  expect(post(2)).toEqual({
    role_id: null,
    stages: ["technical"],
    duration_band: "1-2w",
    difficulty: 4,
    outcome: "withdrew",
    questions: ["Revised"],
    salary_discussed_at_stage: null,
    experience_rating: null,
    description: "Human summary",
    consent: { terms: true, anonymous_publication: true },
  });
  await act(async () => request.resolve(Response.json({ title: "Please retry" }, { status: 503 })));
  expect(await screen.findByText("Please retry")).toBeVisible();
  expect(submit()).toBeEnabled();
  reply({ id: "interview" }, 201);
  fireEvent.click(submit());
  expect(await screen.findByTestId("interview-accepted")).toBeVisible();
  const key = (i: number) => new Headers(transport.mock.calls[i]![1]!.headers).get("Idempotency-Key");
  expect(key(2)).toBeTruthy();
  expect(key(3)).toBe(key(2));
  expect(post(3)).toEqual(post(2));
});

it.each([
  { masked_preview: "Partial", spans: [] },
  { ...ok, blocking: "false" },
  { ...ok, spans: [{ kind: "email", severity: "block", start: 0, end: 3 }] },
])("does not accept a partial or inconsistent privacy preview", async (bad) => {
  show("fa");
  fireEvent.click(document.querySelector("#st-hr")!);
  reply(bad);
  click(fa.form.preview);
  consent();
  consentAnon();
  expect(await screen.findByText(fa.form.previewFailed)).toBeVisible();
  expect(button(fa.common.submit)).toBeDisabled();
  reply({ ...ok, blocking: true, needs_review: true, spans: [{ kind: "email", severity: "block", start: 0, end: 3 }] });
  click(fa.common.retry);
  expect(await screen.findByText(fa.form.piiBlock)).toBeVisible();
  expect(button(fa.common.submit)).toBeDisabled();
  expect(transport.mock.calls.every(([path]) => path === "/api/bff/reviews/preview")).toBe(true);
});
