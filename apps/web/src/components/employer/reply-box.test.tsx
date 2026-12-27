import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import { ReplyBox } from "./reply-box";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

afterEach(() => vi.unstubAllGlobals());

async function propose(text: string) {
  const calls = vi.fn(async (_url: string) => Response.json({ status: "ok", proposal: text }));
  vi.stubGlobal("fetch", calls);
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <ReplyBox companyId="company" targetId="review" kind="review" reply={null} defaultSignature="" />
    </NextIntlClientProvider>,
  );
  fireEvent.click(screen.getByTestId("reply-open"));
  const field = screen.getAllByRole("textbox").find((element) => element instanceof HTMLTextAreaElement)!;
  fireEvent.change(field, { target: { value: "Original reply" } });
  fireEvent.click(screen.getByRole("button", { name: "Refine with AI" }));
  fireEvent.click(screen.getByRole("button", { name: "Clearer" }));
  fireEvent.click(await screen.findByRole("button", { name: "Use this text" }));
  expect(calls).toHaveBeenCalledTimes(1);
  expect(calls.mock.calls[0]?.[0]).toBe("/api/copilot/refine");
  return field;
}

it("keeps the full original reply if accepting would split an emoji or truncate the proposal", async () => {
  const field = await propose("x".repeat(2999) + "🙂");
  expect(field).toHaveValue("Original reply");
  expect(screen.queryByRole("button", { name: "Bring back my text" })).toBeNull();
});

it("accepts and undoes an exact-limit proposal without publishing it", async () => {
  const text = "x".repeat(2998) + "🙂";
  const field = await propose(text);
  expect(field).toHaveValue(text);
  fireEvent.click(screen.getByRole("button", { name: "Bring back my text" }));
  expect(field).toHaveValue("Original reply");
});
