import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { ReplyBox, type Reply } from "./reply-box";

const refresh = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

afterEach(() => {
  vi.unstubAllGlobals();
  refresh.mockClear();
});

const published: Reply = {
  id: "rsp1",
  status: "published",
  body: "Thanks for your feedback.",
  signature: "The team",
  edited: false,
  version: 3,
};

function show(reply: Reply | null, locale: "en" | "fa" = "en") {
  const api = vi.fn().mockResolvedValue(Response.json({}));
  vi.stubGlobal("fetch", api);
  const messages = locale === "fa" ? fa : en;
  const view = (record: Reply | null) => (
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
      <ReplyBox companyId="co" targetId="r" kind="review" reply={record} defaultSignature="Default team" />
    </NextIntlClientProvider>
  );
  const { rerender } = render(view(reply));
  const open = () => fireEvent.click(screen.getByTestId("reply-open"));
  open();
  return {
    api,
    messages,
    open,
    update: (record: Reply | null) => rerender(view(record)),
    body: () => screen.getByRole("textbox", { name: messages.employer.reply }),
    signature: () => screen.getByRole("textbox", { name: new RegExp(messages.employer.signature) }),
    send: () => screen.getByRole("button", { name: messages.employer.send }),
    cancel: () => screen.getByRole("button", { name: messages.common.cancel }),
  };
}

it.each(["en", "fa"] as const)("keeps a draft bound to the version the editor opened in %s", (locale) => {
  const { api, messages, open, update, body, signature, send, cancel } = show(published, locale);
  fireEvent.change(body(), { target: { value: "My unsent revision" } });
  update({ ...published, version: 4, body: "Published by a colleague", signature: null });
  expect(screen.getByRole("alert")).toHaveTextContent(messages.employer.replyChanged);
  expect(body()).toHaveValue("My unsent revision");
  expect(send()).toBeDisabled();
  fireEvent.submit(body().closest("form")!);
  expect(api).not.toHaveBeenCalled();
  fireEvent.click(cancel());
  open();
  expect(body()).toHaveValue("Published by a colleague");
  expect(signature()).toHaveValue("");
  expect(send()).toBeEnabled();
});

it("does not silently convert a new response into an edit or a deleted response into a creation", () => {
  const { api, open, update, body, signature, send, cancel } = show(null);
  expect(signature()).toHaveValue("Default team");
  fireEvent.change(body(), { target: { value: "An initial answer" } });
  update(published);
  expect(send()).toBeDisabled();
  fireEvent.click(cancel());
  open();
  update(null);
  expect(send()).toBeDisabled();
  fireEvent.click(cancel());
  open();
  expect(body()).toHaveValue("");
  expect(api).not.toHaveBeenCalled();
});

it("keeps a refused edit for copying and requests fresh data before another edit", async () => {
  const { api, messages, body, send } = show(published);
  api.mockResolvedValueOnce(Response.json({ code: "version-conflict" }, { status: 412 }));
  fireEvent.change(body(), { target: { value: "Still my draft" } });
  fireEvent.click(send());
  expect(await screen.findByRole("alert")).toHaveTextContent(messages.employer.replyChanged);
  expect(refresh).toHaveBeenCalledOnce();
  expect(send()).toBeDisabled();
  expect(body()).toHaveValue("Still my draft");
});

it("sends an explicit signature removal and keeps only one edit in flight", async () => {
  const { api, body, signature, send, cancel } = show(published);
  const pending = Promise.withResolvers<Response>();
  api.mockReturnValueOnce(pending.promise);
  fireEvent.change(signature(), { target: { value: "" } });
  fireEvent.click(send());
  expect(body()).toHaveAttribute("readonly");
  expect(cancel()).toBeDisabled();
  fireEvent.submit(body().closest("form")!);
  expect(api).toHaveBeenCalledOnce();
  const [url, options] = api.mock.calls[0]!;
  expect(url).toBe("/api/bff/employer/responses/rsp1");
  expect(options).toMatchObject({ method: "PATCH", headers: { "If-Match": '"3"' } });
  expect(JSON.parse(options.body)).toEqual({ body: published.body, signature: "" });
  pending.resolve(Response.json({ ...published, signature: "", version: 4 }));
  await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
  expect(screen.getByTestId("reply-open")).toBeEnabled();
});
