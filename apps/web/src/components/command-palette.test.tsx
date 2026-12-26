import type { ComponentProps } from "react";
import { UIProvider } from "@resana/ui/provider";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { AccountRail } from "./account-rail";

const locationChanged = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({
  usePathname: () => "/me/settings",
  Link: ({ href, children, onClick, className, "aria-current": current }: ComponentProps<"a">) => (
    <a
      href={href}
      className={className}
      aria-current={current}
      onClick={(e) => {
        e.preventDefault();
        onClick?.(e);
        locationChanged(href);
      }}
    >
      {children}
    </a>
  ),
}));
afterEach(() => {
  locationChanged.mockClear();
  vi.unstubAllGlobals();
});

function draw(locale: "en" | "fa" = "en", moderator = false) {
  const request = vi.fn();
  vi.stubGlobal("fetch", request);
  const t = locale === "en" ? en : fa;
  const items = [
    { href: "/me", label: t.nav.me },
    { href: "/contribute", label: t.nav.contribute },
  ];
  if (moderator) items.push({ href: "/console/moderation", label: t.nav.console });
  render(
    <NextIntlClientProvider locale={locale} timeZone="UTC" messages={t}>
      <UIProvider locale={locale}>
        <input aria-label="Outside" />
        <AccountRail title={t.nav.account} items={items} />
      </UIProvider>
    </NextIntlClientProvider>,
  );
  return { request, t, user: userEvent.setup() };
}

it("filters only existing destinations, hides moderator pages, and never searches typed text on the network", async () => {
  const { user, request } = draw();
  const trigger = screen.getByRole("button", { name: /Go to a page/ });
  await user.click(trigger);
  const dialog = within(await screen.findByRole("dialog"));
  const field = dialog.getByRole("searchbox", { name: en.nav.findPage });
  expect(field).toHaveFocus();
  expect(dialog.queryByRole("link", { name: en.nav.console })).toBeNull();
  await user.type(field, "A private phrase");
  expect(dialog.getByRole("status")).toHaveTextContent(en.nav.noPage);
  await user.keyboard("{Enter}");
  expect(locationChanged).not.toHaveBeenCalled();
  await user.clear(field);
  await user.type(field, "COMPARE");
  expect(dialog.getByRole("link")).toHaveAttribute("href", "/salaries/compare");
  fireEvent.keyDown(field, { key: "Enter", isComposing: true, keyCode: 229 });
  expect(locationChanged).not.toHaveBeenCalled();
  await user.keyboard("{Enter}");
  expect(locationChanged).toHaveBeenCalledWith("/salaries/compare");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(request).not.toHaveBeenCalled();
});

it("recognizes the physical shortcut on a Persian keyboard, restores focus and clears an abandoned filter", async () => {
  const { user } = draw("fa", true);
  const me = screen.getByRole("link", { name: fa.nav.me });
  expect(me).toHaveAttribute("aria-current", "page");
  me.focus();
  fireEvent.keyDown(me, { key: "ن", code: "KeyK", metaKey: true });
  const dialog = within(await screen.findByRole("dialog"));
  expect(dialog.getByRole("link", { name: fa.nav.console })).toHaveAttribute("href", "/console/moderation");
  await user.keyboard("{ArrowUp}");
  expect(dialog.getByRole("link", { name: fa.nav.calculator })).toHaveFocus();
  await user.keyboard("{ArrowDown}");
  expect(dialog.getByRole("searchbox")).toHaveFocus();
  await user.type(dialog.getByRole("searchbox"), "شركت ها");
  expect(dialog.getByRole("link")).toHaveAttribute("href", "/companies");
  await user.keyboard("{ArrowDown}");
  expect(dialog.getByRole("link")).toHaveFocus();
  await user.keyboard("{Escape}");
  await waitFor(() => expect(me).toHaveFocus());
  await user.keyboard("{Control>}k{/Control}");
  expect(await screen.findByRole("searchbox")).toHaveValue("");
  expect(locationChanged).not.toHaveBeenCalled();
});

it("leaves text editing, other dialogs and modified keyboard commands alone", async () => {
  draw();
  const field = screen.getByLabelText("Outside");
  fireEvent.keyDown(field, { key: "k", ctrlKey: true });
  fireEvent.keyDown(document.body, { key: "K", shiftKey: true, metaKey: true });
  fireEvent.keyDown(document.body, { key: "k", ctrlKey: true, isComposing: true });
  const other = render(<div role="alertdialog" aria-label="Confirm" />);
  fireEvent.keyDown(document.body, { key: "k", ctrlKey: true });
  other.unmount();
  expect(screen.queryByRole("dialog")).toBeNull();
});
