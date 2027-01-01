import type { ComponentProps } from "react";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@resana/ui/dropdown-menu";
import { UIProvider } from "@resana/ui/provider";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { AccountRail } from "./account-rail";

const path = vi.hoisted(() => ({ current: "/me" }));
vi.mock("@/i18n/navigation", () => ({
  usePathname: () => path.current,
  Link: ({ href, children }: ComponentProps<"a">) => <a href={href}>{children}</a>,
}));

function account(locale: "en" | "fa") {
  const t = locale === "en" ? en : fa;
  return (
    <NextIntlClientProvider locale={locale} timeZone="UTC" messages={t}>
      <UIProvider locale={locale}>
        <DropdownMenu>
          <DropdownMenuTrigger>{t.nav.me}</DropdownMenuTrigger>
          <DropdownMenuContent>
            <DropdownMenuItem>{t.me.settings}</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <AccountRail title={t.nav.account} items={[{ href: "/me", label: t.nav.me }]} />
      </UIProvider>
    </NextIntlClientProvider>
  );
}

it.each(["en", "fa"] as const)("preserves focus in the %s account menu until Escape", async (locale) => {
  const user = userEvent.setup();
  render(account(locale));
  const trigger = screen.getByRole("button", { name: locale === "en" ? en.nav.me : fa.nav.me });
  trigger.focus();
  await user.keyboard("{ArrowDown}");
  const item = await screen.findByRole("menuitem");
  await waitFor(() => expect(item).toHaveFocus());
  const shortcut = { key: locale === "en" ? "k" : "ن", code: "KeyK", ctrlKey: true };
  fireEvent.keyDown(item, shortcut);
  expect(screen.queryByRole("dialog", { hidden: true })).toBeNull();
  expect(item).toHaveFocus();
  await user.keyboard("{Escape}");
  await waitFor(() => expect(trigger).toHaveFocus());
  fireEvent.keyDown(trigger, shortcut);
  expect(await screen.findByRole("searchbox")).toHaveFocus();
  await user.keyboard("{Escape}");
  await waitFor(() => expect(trigger).toHaveFocus());
});

it("keeps a live filter on rerender but abandons it on account page changes", async () => {
  const user = userEvent.setup();
  const { rerender } = render(account("en"));
  await user.click(within(screen.getByRole("navigation")).getByRole("button"));
  await user.type(screen.getByRole("searchbox"), "Salary");
  rerender(account("en"));
  expect(screen.getByRole("searchbox")).toHaveValue("Salary");
  path.current = "/me/contributions";
  rerender(account("en"));
  expect(screen.queryByRole("dialog")).toBeNull();
  path.current = "/me";
  rerender(account("en"));
  expect(screen.queryByRole("dialog")).toBeNull();
  await user.click(within(screen.getByRole("navigation")).getByRole("button"));
  expect(screen.getByRole("searchbox")).toHaveValue("");
});

it("clears search on a history change within the same account path", async () => {
  const user = userEvent.setup();
  render(account("fa"));
  const button = within(screen.getByRole("navigation")).getByRole("button");
  await user.click(button);
  await user.type(screen.getByRole("searchbox"), "گزارش");
  act(() => {
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  expect(screen.queryByRole("dialog")).toBeNull();
  await waitFor(() => expect(button).toHaveFocus());
  await user.click(button);
  expect(screen.getByRole("searchbox")).toHaveValue("");
});
