import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import type { Settings } from "@/lib/types";
import { AccountActions } from "./account-actions";
import { SettingsForm } from "./settings-form";

const { refresh } = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
const transport = vi.fn<typeof fetch>();
beforeEach(() => {
  refresh.mockClear();
  transport.mockReset();
  vi.stubGlobal("fetch", transport);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
const button = (name: string) => screen.getByRole("button", { name });
const radio = (name: string, value: string) =>
  document.querySelector<HTMLInputElement>(`input[name="${name}"][value="${value}"]`)!;
const initial: Settings = {
  language: "fa",
  display_basis: "nominal",
  display_pay: "net",
  display_unit: "toman",
  low_data_mode: "auto",
  notify: { employer_response: ["in_app"], access_expiry: ["email"] },
};
const pending = () => {
  const request = Promise.withResolvers<Response>();
  transport.mockReturnValueOnce(request.promise);
  return async (data: unknown, status = 200) => act(async () => request.resolve(Response.json(data, { status })));
};

it.each(["fa", "en"] as const)(
  "identifies each notification by purpose and clears the save notice on edit in %s",
  async (locale) => {
    const messages = locale === "en" ? en : fa;
    render(
      <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
        <SettingsForm initial={initial} />
      </NextIntlClientProvider>,
    );
    const channel = (name: keyof typeof en.me.notify, medium: keyof typeof en.me.channel) =>
      screen.getByRole("checkbox", { name: messages.me.notify[name] + " · " + messages.me.channel[medium] });
    expect(channel("employer_response", "in_app")).toBeChecked();
    expect(screen.getByRole("radio", { name: messages.me.persian })).toBeChecked();
    expect(screen.getByRole("radio", { name: messages.me.english })).not.toBeChecked();
    expect(channel("access_expiry", "email")).toBeChecked();
    fireEvent.click(channel("access_expiry", "email"));
    fireEvent.click(channel("contribution_status", "email"));
    for (const [name, value] of [
      ["lang", "en"],
      ["basis", "real"],
      ["unit", "rial"],
      ["pay", "gross"],
      ["low", "on"],
    ] as const) {
      fireEvent.click(radio(name, value));
    }
    const save = button(messages.common.save);
    const finish = pending();
    fireEvent.click(save);
    await waitFor(() => expect(save).toBeDisabled());
    expect(radio("pay", "net")).toBeDisabled();
    expect(channel("contribution_status", "email")).toBeDisabled();
    const [url, options] = transport.mock.calls[0]!;
    expect(url).toBe("/api/bff/me/settings");
    expect(options?.method).toBe("PATCH");
    expect(JSON.parse(String(options?.body))).toEqual({
      language: "en",
      display_basis: "real",
      display_pay: "gross",
      display_unit: "rial",
      low_data_mode: "on",
      notify: { employer_response: ["in_app"], access_expiry: [], contribution_status: ["email"] },
    });
    await finish({});
    expect(screen.getByTestId("settings-saved")).toHaveTextContent(messages.common.saved);
    fireEvent.click(radio("low", "off"));
    expect(screen.queryByTestId("settings-saved")).toBeNull();
    const fail = pending();
    fireEvent.click(save);
    await fail({ title: "Please retry" }, 503);
    expect(screen.getByText("Please retry")).toBeVisible();
    expect(radio("low", "off")).toBeChecked();
    expect(channel("contribution_status", "email")).toBeChecked();
  },
);

function account() {
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="Asia/Tehran">
      <AccountActions firstJobAvailable={false} />
    </NextIntlClientProvider>,
  );
}

it("holds typed confirmation while saving and resets it after a successful response", async () => {
  account();
  expect(screen.queryByText(en.me.firstJob)).toBeNull();
  fireEvent.click(screen.getByText(en.me.deleteAll));
  const confirm = screen.getByRole("textbox");
  const submit = button(en.common.delete);
  expect(submit).toBeDisabled();
  fireEvent.change(confirm, { target: { value: "delete" } });
  fireEvent.submit(confirm.closest("form")!);
  expect(transport).not.toHaveBeenCalled();
  fireEvent.change(confirm, { target: { value: "DELETE" } });
  const refuse = pending();
  fireEvent.click(submit);
  expect(confirm).toBeDisabled();
  expect(button(en.me.export)).toBeDisabled();
  fireEvent.submit(confirm.closest("form")!);
  expect(transport).toHaveBeenCalledOnce();
  expect(transport.mock.calls[0]![0]).toBe("/api/bff/me/contributions");
  expect(transport.mock.calls[0]![1]?.method).toBe("DELETE");
  await refuse({ title: "Not accepted" }, 409);
  expect(screen.getByText("Not accepted")).toBeVisible();
  expect(confirm).toHaveValue("DELETE");
  expect(refresh).not.toHaveBeenCalled();
  const finish = pending();
  fireEvent.click(submit);
  await finish({ deleted: true });
  expect(screen.getByText(en.me.deleted)).toBeVisible();
  expect(confirm).toHaveValue("");
  expect(submit).toBeDisabled();
  expect(refresh).toHaveBeenCalledOnce();
});

it("reports an incomplete export instead of offering an empty download", async () => {
  account();
  const downloaded = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  const create = vi.fn().mockReturnValue("blob:test");
  const release = vi.fn();
  vi.stubGlobal(
    "URL",
    class extends URL {
      static override createObjectURL = create;
      static override revokeObjectURL = release;
    },
  );
  const finish = pending();
  fireEvent.click(button(en.me.export));
  expect(button(en.me.export)).toBeDisabled();
  await finish(null);
  expect(downloaded).not.toHaveBeenCalled();
  expect(screen.getByText(en.common.failed)).toBeVisible();
  const retry = pending();
  fireEvent.click(button(en.me.export));
  await retry({ items: [] });
  expect(create).toHaveBeenCalledOnce();
  expect(downloaded).toHaveBeenCalledOnce();
  expect(release).toHaveBeenCalledWith("blob:test");
  expect(screen.queryByText(en.common.failed)).toBeNull();
  expect(refresh).not.toHaveBeenCalled();
});
