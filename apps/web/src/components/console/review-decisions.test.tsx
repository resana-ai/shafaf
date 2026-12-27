import type { ReactElement } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import { CaseDecision } from "./case-decision";
import { Highlighted } from "./highlighted";
import { ClaimActions, MergeForm, SuggestionActions, TakedownActions } from "./ops-forms";

const refresh = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
afterEach(() => {
  refresh.mockClear();
  vi.unstubAllGlobals();
});

function open(view: ReactElement) {
  const api = vi.fn();
  vi.stubGlobal("fetch", api);
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="UTC">
      {view}
    </NextIntlClientProvider>,
  );
  return {
    api,
    reply: (data: unknown = {}, status = 200) => api.mockResolvedValueOnce(Response.json(data, { status })),
    posted: (n = 0) => JSON.parse(api.mock.calls[n]![1].body),
  };
}
const t = en.console;
const change = (target: Element, value: string) => fireEvent.change(target, { target: { value } });
const button = (name: string) => screen.getByRole("button", { name });
const click = (name: string) => fireEvent.click(button(name));
const checked = () => waitFor(() => expect(refresh).toHaveBeenCalledOnce());
const companies = [
  { id: "first", name: "Atlas" },
  { id: "second", name: "Orion" },
  { id: "third", name: "Alto" },
];

it("does not announce a completed removal on the first moderator's receipt", async () => {
  const { reply, posted, api } = open(<CaseDecision id="case7" status="claimed" claimedByMe queue="report" />);
  change(screen.getByTestId("decision"), "remove");
  change(screen.getAllByRole("combobox")[1]!, "personal_data");
  change(screen.getByRole("textbox"), "A phone number is visible.");
  reply({ status: "awaiting_second_moderator", case_id: "case7" });
  click(t.decide);
  await checked();
  expect(screen.getByText(t.awaitingSecond)).toBeVisible();
  expect(screen.queryByText(t.decided)).not.toBeInTheDocument();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  expect(api.mock.calls[0]![0]).toBe("/api/bff/moderation/cases/case7/decisions");
  expect(posted()).toEqual({
    decision: "remove",
    reason_code: "personal_data",
    note: "A phone number is visible.",
    mask_kinds: null,
  });
});

it("asks for a claim explicitly without sending a decision and keeps conflicts visible", async () => {
  const { reply, api } = open(<CaseDecision id="case4" status="open" claimedByMe={false} queue="review" />);
  reply({ title: "Another reviewer owns this case" }, 409);
  click(t.claim);
  await screen.findByText("Another reviewer owns this case");
  expect(refresh).not.toHaveBeenCalled();
  reply({ status: "claimed" });
  click(t.claim);
  await checked();
  expect(api.mock.calls.map(([url]) => url)).toEqual(Array(2).fill("/api/bff/moderation/cases/case4/claim"));
});

it("posts only the selected masking categories, then clears them when choosing another outcome", async () => {
  const { reply, posted } = open(<CaseDecision id="case5" status="claimed" claimedByMe queue="appeal" />);
  expect(screen.getByTestId("decision")).toHaveValue("restore");
  change(screen.getByTestId("decision"), "publish_masked");
  change(screen.getAllByRole("textbox")[0]!, "email, mobile");
  reply({ title: "Choose another decision" }, 422);
  click(t.decide);
  await screen.findByText("Choose another decision");
  expect(posted().mask_kinds).toEqual(["email", "mobile"]);
  change(screen.getByTestId("decision"), "needs_changes");
  reply({ status: "decided" });
  click(t.decide);
  await checked();
  expect(posted(1).mask_kinds).toBeNull();
  expect(screen.getByText(t.decided)).toBeVisible();
});

it.each([
  ["needs_other", true, t.awaitingSecond],
  ["needs_other", false, t.independentReview],
  ["claimed_elsewhere", false, t.claimedElsewhere],
] as const)("keeps an ineligible reviewer read-only after reload (%s, pending=%s)", (access, pending, text) => {
  const { api } = open(
    <CaseDecision
      id="case7"
      status="claimed"
      claimedByMe={false}
      reviewAccess={access}
      awaitingSecond={pending}
      queue={pending ? "report" : "appeal"}
    />,
  );
  expect(screen.getByText(text)).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  expect(api).not.toHaveBeenCalled();
});

it("lets an eligible second moderator take over an old claim without preselecting any outcome", async () => {
  const { reply, api, posted } = open(
    <CaseDecision id="case7" status="claimed" claimedByMe={false} reviewAccess="ready" awaitingSecond queue="report" />,
  );
  expect(button(t.claim)).toBeVisible();
  expect(screen.getByTestId("decision")).toHaveValue("");
  expect(button(t.decide)).toBeDisabled();
  expect(api).not.toHaveBeenCalled();
  change(screen.getByTestId("decision"), "keep");
  reply({ status: "decided" });
  click(t.decide);
  await checked();
  expect(posted().decision).toBe("keep");
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it("keeps a decided case read-only", () => {
  const { api } = open(<CaseDecision id="case4" status="decided" claimedByMe queue="review" />);
  expect(screen.getByText(t.decided)).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  expect(api).not.toHaveBeenCalled();
});

it("marks the individual flagged ranges in reading order without rendering overlaps twice", () => {
  const spans = [
    { start: 7, end: 11, kind: "email", severity: "warning" },
    { start: 1, end: 3, kind: "name", severity: "warning" },
    { start: 0, end: 3, kind: "mobile", severity: "block" },
  ];
  const { container } = render(<Highlighted text="one to four" spans={spans} />);
  expect(container).toHaveTextContent("one[mobile] to four[email]");
  expect(screen.getByTitle("mobile")).toHaveTextContent("one");
  expect(spans[0]!.start).toBe(7);
});

it.each([false, true])("records only the acknowledgment selected by the moderator with hide=%s", async (hide) => {
  const { api, reply, posted } = open(<TakedownActions id="case1" state="received" />);
  expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  reply();
  click(hide ? t.acknowledgeHide : t.acknowledge);
  await checked();
  expect(posted()).toEqual({ action: "acknowledge", interim_hide: hide });
  expect(api.mock.calls[0]![0]).toBe("/api/bff/moderation/takedowns/case1/decisions");
});

it("requires a written reason for review and keeps it available when another person must decide", async () => {
  const { reply, posted } = open(<TakedownActions id="case2" state="under_review" />);
  const note = "Remove the personal details in the first line.";
  expect(button(t.decide)).toBeDisabled();
  change(screen.getByRole("combobox"), "partial_mask");
  change(screen.getByRole("textbox"), note);
  reply({ title: "Another moderator is required" }, 403);
  click(t.decide);
  await screen.findByText("Another moderator is required");
  expect(screen.getByRole("textbox")).toHaveValue(note);
  expect(posted()).toEqual({ action: "decide", decision: "partial_mask", reason_code: "takedown", text: note });
  expect(refresh).not.toHaveBeenCalled();
});

it("maps a suggestion to the specific selected company", async () => {
  const { reply, posted } = open(<SuggestionActions id="s1" candidates={companies} />);
  change(screen.getByRole("combobox"), "third");
  reply();
  click(t.mergeInto);
  await checked();
  expect(posted()).toEqual({ decision: "merge", merge_into: "third" });
});

it.each(["approve", "reject"] as const)("permits %s without offering an empty merge", async (decision) => {
  const { reply, posted } = open(<SuggestionActions id="s1" candidates={[]} />);
  expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  reply();
  click(t[decision]);
  await checked();
  expect(posted()).toEqual({ decision });
});

it("allows asking for employer evidence without approving the page", async () => {
  const { reply, posted } = open(<ClaimActions id="c5" />);
  reply();
  click(t.claimDecisions.needs_evidence);
  await checked();
  expect(posted()).toEqual({ decision: "needs_evidence" });
});

it("prevents merging a company into itself and keeps the order of both selected companies", async () => {
  const { reply, posted } = open(<MergeForm companies={companies} />);
  const [source, target] = screen.getAllByRole("combobox");
  change(source!, "second");
  expect(button(t.merge)).toBeDisabled();
  change(target!, "third");
  reply();
  click(t.merge);
  await checked();
  expect(posted()).toEqual({ source_id: "second", target_id: "third" });
});
