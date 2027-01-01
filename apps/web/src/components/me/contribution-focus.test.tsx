import { UIProvider } from "@resana/ui/provider";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import type { OwnItem } from "@/lib/types";
import { ContributionList } from "./contribution-list";

vi.mock("next/navigation", async (original) => ({ ...(await original<object>()), useRouter: () => ({}) }));
afterEach(() => {
  vi.unstubAllGlobals();
});

const interview: OwnItem = {
  id: "first",
  kind: "interview",
  status: "pending_moderation",
  version: 2,
  difficulty: 3,
  can_edit: true,
  can_delete: true,
  questions: ["Which part did you work on?"],
};

for (const locale of ["en", "fa"] as const) {
  const messages = locale === "en" ? en : fa;
  it.each(["edit", "appeal", "delete"] as const)("returns from %s to the exact row in " + locale, async (action) => {
    const user = userEvent.setup();
    const request = vi.fn();
    vi.stubGlobal("fetch", request);
    const first = action === "appeal" ? { ...interview, status: "rejected", case_id: "case-first" } : interview;
    const second = { ...first, id: "second", case_id: first.case_id ? "case-second" : null };
    const label = { edit: messages.me.editInterview, appeal: messages.me.appeal, delete: messages.common.delete };
    render(
      <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
        <UIProvider locale={locale}>
          <ContributionList add="/contribute/interview" items={[first, second]} locale={locale} />
        </UIProvider>
      </NextIntlClientProvider>,
    );
    const triggers = screen.getAllByRole("button", { name: label[action] });
    expect(triggers).toHaveLength(2);
    const trigger = triggers[1]!;
    const role = action === "delete" ? "alertdialog" : "dialog";
    await user.click(trigger);
    const dialog = await screen.findByRole(role);
    await waitFor(() => expect(dialog.contains(document.activeElement)).toBe(true));
    await user.keyboard("{Escape}");
    await waitFor(() => expect(trigger).toHaveFocus());
    expect(screen.queryByRole(role)).toBeNull();
    await user.keyboard("{Enter}");
    const reopened = await screen.findByRole(role);
    if (action === "delete") {
      const cancel = within(reopened).getByRole("button", { name: messages.common.cancel });
      await waitFor(() => expect(cancel).toHaveFocus());
      await user.click(cancel);
    } else {
      await user.keyboard("{Escape}");
    }
    await waitFor(() => expect(trigger).toHaveFocus());
    expect(screen.queryByRole(role)).toBeNull();
    expect(request).not.toHaveBeenCalled();
  });
}
