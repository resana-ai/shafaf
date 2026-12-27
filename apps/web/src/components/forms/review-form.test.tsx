import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { RATING_KEYS } from "@/lib/format";
import { ReviewForm } from "./review-form";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
afterEach(() => vi.unstubAllGlobals());

function show(size: string | null, locale: "fa" | "en" = "en") {
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en} timeZone="Asia/Tehran">
      <ReviewForm locale={locale} initialCompany={{ id: "acme", slug: "acme", label: "Acme", size_band: size }} />
    </NextIntlClientProvider>,
  );
}

async function scoreAndPreview() {
  await userEvent.click(screen.getByRole("button", { name: en.common.next }));
  for (const key of RATING_KEYS) {
    const group = screen.getByRole("radiogroup", { name: en.rating[key] });
    await userEvent.click(within(group).getByRole("radio", { name: "4" }));
  }
  fireEvent.change(screen.getByRole("textbox", { name: new RegExp(en.company.pros) }), {
    target: { value: "Clear priorities and realistic timescales." },
  });
  fireEvent.change(screen.getByRole("textbox", { name: new RegExp(en.company.cons) }), {
    target: { value: "I found recurring meetings interrupted focus time." },
  });
  await userEvent.click(screen.getByRole("button", { name: en.common.next }));
}

it("shows the receiving company, requires a successful preview and clears consent after editing", async () => {
  const api = vi
    .fn()
    .mockResolvedValueOnce(Response.json({}, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ spans: [], blocking: false, masked_preview: "Preview text" }));
  vi.stubGlobal("fetch", api);
  show("10-19");
  expect(screen.queryByText(en.form.family)).not.toBeInTheDocument();
  await scoreAndPreview();
  await screen.findByText(en.form.previewFailed);
  expect(screen.getByRole("heading", { name: /Acme/ })).toBeVisible();
  expect(screen.getByText(en.company.smallCompanyNote)).toBeVisible();
  expect(screen.queryByText(en.company.current)).not.toBeInTheDocument();
  for (const input of screen.getAllByRole("checkbox")) await userEvent.click(input);
  expect(screen.getByRole("button", { name: en.common.submit })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: en.common.retry }));
  await screen.findByText("Preview text");
  await waitFor(() => expect(screen.getByRole("button", { name: en.common.submit })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: en.common.back }));
  api.mockResolvedValueOnce(Response.json({ spans: [], blocking: false, masked_preview: "Revised preview" }));
  await userEvent.click(screen.getByRole("button", { name: en.common.next }));
  await screen.findByText("Revised preview");
  expect(screen.getByRole("button", { name: en.common.submit })).toBeDisabled();
  expect(api.mock.calls.every(([path]) => path === "/api/bff/reviews/preview")).toBe(true);
});

it("explains conditional publication for larger companies and sends no metadata to the preview service", async () => {
  const api = vi.fn().mockResolvedValue(Response.json({ spans: [], blocking: false, masked_preview: "Preview" }));
  vi.stubGlobal("fetch", api);
  show("50-199");
  await userEvent.selectOptions(screen.getByRole("combobox", { name: new RegExp(en.form.family) }), "software");
  await scoreAndPreview();
  await screen.findByText(en.company.groupNote);
  expect(screen.getByText(new RegExp(en.form.conditionalFields))).toHaveTextContent(en.families.software);
  expect(api.mock.calls[0]![1].body).not.toContain("software");
});

it("keeps unknown-size companies private in Persian", () => {
  show(null, "fa");
  expect(screen.getByText(fa.company.smallCompanyNote)).toBeVisible();
  expect(screen.queryByText(fa.form.family)).not.toBeInTheDocument();
});
