import type { ReactElement } from "react";
import { UIProvider } from "@resana/ui/provider";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createTranslator, NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import { ReviewActions } from "./review-actions";
import { EmployerReply, InterviewCard, ReviewCard } from "./review-card";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
vi.mock("next-intl/server", () => ({
  getTranslations: async (namespace: "company" | "rating" | "families") =>
    createTranslator({ namespace, messages: en, locale: "en" }),
}));

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "shafaf_in=; Max-Age=0; path=/";
  history.replaceState(null, "", "/");
});

const t = en.company;
const r = en.report;
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

function draw(view: ReactElement, signed = true) {
  if (signed) document.cookie = "shafaf_in=1; path=/";
  const api = vi.fn();
  vi.stubGlobal("fetch", api);
  render(
    <NextIntlClientProvider locale="en" timeZone="UTC" messages={en}>
      <UIProvider locale="en">{view}</UIProvider>
    </NextIntlClientProvider>,
  );
  return api;
}

it("reports the published employer reply itself, keeps the note for retry, and never offers votes for replies", async () => {
  const api = draw(
    await EmployerReply({
      reply: {
        id: "rep_7",
        body: "Reply text",
        signature: "Operations",
        edited: true,
        responded_to_older_version: true,
      },
    }),
  );
  expect(screen.getByText(t.olderVersion)).toBeVisible();
  expect(screen.queryByTestId("vote")).not.toBeInTheDocument();
  click(r.responseAction);
  const reason = await screen.findByRole("combobox");
  fireEvent.change(reason, { target: { value: "spam" } });
  const note = screen.getByRole("textbox");
  fireEvent.change(note, { target: { value: "Check the repeated link." } });
  api.mockResolvedValueOnce(Response.json({ title: "Try again later" }, { status: 503 }));
  click(r.send);
  await screen.findByText("Try again later");
  expect(note).toHaveValue("Check the repeated link.");
  api.mockResolvedValueOnce(Response.json({ id: "rep_9" }, { status: 201 }));
  click(r.send);
  await screen.findByText(r.sent);
  expect(screen.queryByRole("button", { name: r.send })).toBeNull();
  expect(api.mock.calls[1]![0]).toBe("/api/bff/content-reports");
  expect(JSON.parse(api.mock.calls[1]![1].body)).toEqual({
    target_type: "response",
    target_id: "rep_7",
    reason: "spam",
    note: "Check the repeated link.",
  });
});

it("never shows removed reply content, its signature or a report action", async () => {
  draw(await EmployerReply({ reply: { id: "rep_7", body: "Private text", signature: "Office", hidden: true } }));
  expect(screen.getByText(t.replyRemoved)).toBeVisible();
  expect(screen.queryByText(/Private text|Office/)).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("restores a reader’s place when a report requires sign-in", async () => {
  history.replaceState(null, "", "/en/companies/cedar/reviews?sort=newest#review");
  const api = draw(<ReviewActions id="r7" kind="review" />, false);
  click(r.action);
  expect(await screen.findByRole("link", { name: r.signin })).toHaveAttribute(
    "href",
    "/api/auth/login?returnTo=%2Fen%2Fcompanies%2Fcedar%2Freviews%3Fsort%3Dnewest%23review",
  );
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(api).not.toHaveBeenCalled();
});

it("undoes review votes only on a receipt and leaves the vote intact when removal fails", async () => {
  const api = draw(
    await ReviewCard({
      locale: "en",
      review: {
        id: "r7",
        company_id: "co7",
        employment_status: "current",
        role_family: null,
        tenure_band: null,
        ratings: { overall: 4, growth: 5 },
        pros: "Teamwork",
        cons: "Shifts",
        advice: "Stagger shifts",
        verified: true,
        edited: true,
        solicited: true,
        season: "Autumn",
        helpful: null,
        response: null,
      },
    }),
  );
  expect(screen.getByRole("link", { name: t.permalink })).toHaveAttribute("href", "/reviews/r7");
  api.mockResolvedValueOnce(Response.json({ status: "voted" }));
  click(t.helpfulAction);
  expect(await screen.findByRole("button", { name: t.undoVote })).toHaveAttribute("aria-pressed", "true");
  api.mockResolvedValueOnce(Response.json({ title: "Please retry" }, { status: 503 }));
  click(t.undoVote);
  await screen.findByText("Please retry");
  expect(screen.getByTestId("vote")).toHaveAttribute("aria-pressed", "true");
  api.mockResolvedValueOnce(new Response(null, { status: 204 }));
  click(t.undoVote);
  await waitFor(() => expect(screen.getByTestId("vote")).toHaveAttribute("aria-pressed", "false"));
  expect(screen.queryByText("Please retry")).toBeNull();
  expect(api.mock.calls.map(([path, init]) => [path, init.method])).toEqual(
    ["PUT", "DELETE", "DELETE"].map((method) => ["/api/bff/reviews/r7/vote", method]),
  );
});

it("does not offer an unsupported interview undo after voting", async () => {
  const api = draw(
    await InterviewCard({
      locale: "en",
      item: {
        id: "i1",
        difficulty: 3,
        duration_band: "2-3",
        stages: ["phone_screen", "technical"],
        questions: ["How do you prioritize tasks?"],
        outcome: "offer",
        salary_discussed_at_stage: "phone_screen",
        description: "A short coding exercise",
        season: "Spring",
        verified: true,
        edited: true,
      },
    }),
  );
  expect(screen.getByText("How do you prioritize tasks?")).toBeVisible();
  api.mockResolvedValueOnce(Response.json({ status: "voted" }));
  click(t.helpfulAction);
  expect(await screen.findByRole("button", { name: t.voted })).toBeDisabled();
  click(t.voted);
  expect(api).toHaveBeenCalledTimes(1);
  expect(api.mock.calls[0]![0]).toBe("/api/bff/interviews/i1/vote");
});
