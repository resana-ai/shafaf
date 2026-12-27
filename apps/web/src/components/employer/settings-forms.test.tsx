import type { ReactElement } from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { CompanyInfoForm, MembersManager, OrgSettingsForm } from "./settings-forms";

const refresh = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

afterEach(() => {
  vi.unstubAllGlobals();
  refresh.mockClear();
});

function show(view: ReactElement, locale: "en" | "fa" = "en") {
  const api = vi.fn();
  vi.stubGlobal("fetch", api);
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en} timeZone="Asia/Tehran">
      {view}
    </NextIntlClientProvider>,
  );
  return {
    api,
    reject: () => api.mockResolvedValueOnce(Response.json({ title: "A newer edit exists" }, { status: 409 })),
    accept: () => api.mockResolvedValueOnce(Response.json({})),
    payload: (i: number) => JSON.parse(api.mock.calls[i]![1].body),
  };
}
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const type = (node: Element, value: string) => fireEvent.change(node, { target: { value } });

it("keeps a refused signature and only shows Saved for persisted values", async () => {
  const { payload, reject, accept, api } = show(
    <OrgSettingsForm initial={{ notify_new_review: "instant", response_signature: null, weekly_digest: true }} />,
  );
  fireEvent.click(screen.getByRole("radio", { name: en.employer.daily }));
  fireEvent.click(screen.getByRole("switch"));
  const signature = screen.getByRole("textbox");
  type(signature, "People Ops");
  reject();
  click(en.common.save);
  await screen.findByText("A newer edit exists");
  expect(signature).toHaveValue("People Ops");
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  accept();
  click(en.common.save);
  await screen.findByText(en.common.saved);
  expect(payload(1)).toEqual({ notify_new_review: "daily", response_signature: "People Ops", weekly_digest: false });
  expect(api.mock.calls[1]![0]).toBe("/api/bff/employer/settings");
  expect(api.mock.calls[1]![1].method).toBe("PATCH");
  type(signature, "");
  expect(screen.queryByText(en.common.saved)).not.toBeInTheDocument();
  accept();
  click(en.common.save);
  await screen.findByText(en.common.saved);
  expect(payload(2).response_signature).toBeNull();
});

function company(linked = false, cities = ["yazd"]) {
  return (
    <CompanyInfoForm
      companyId="c3"
      locale="fa"
      version={7}
      initial={{ website_domain: "glow.example.test", size_band: null, cities }}
      cityOptions={[{ value: "qom", label: "قم" }]}
      coreLinked={linked}
    />
  );
}

it("does not present the editor for a company linked to Core", () => {
  const { api } = show(company(true), "fa");
  expect(screen.getByText(fa.employer.core)).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  expect(api).not.toHaveBeenCalled();
});

it("preserves previously saved cities after a refresh and binds the exact profile version on retry", async () => {
  const { api, payload, reject, accept } = show(company(), "fa");
  expect(screen.getByRole("checkbox", { name: "yazd" })).toBeChecked();
  const city = screen.getByRole("checkbox", { name: "قم" });
  fireEvent.click(city);
  const website = screen.getByRole("textbox");
  expect(website).toHaveValue("https://glow.example.test");
  type(website, "");
  type(screen.getByRole("combobox"), "20-49");
  reject();
  click(fa.common.save);
  await screen.findByText("A newer edit exists");
  expect(refresh).not.toHaveBeenCalled();
  expect(city).toBeChecked();
  accept();
  click(fa.common.save);
  await screen.findByText(fa.common.saved);
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(api.mock.calls[1]![1].headers["If-Match"]).toBe('"7"');
  expect(payload(1)).toEqual({ website: null, size_band: "20-49", cities: ["yazd", "qom"] });
  fireEvent.click(city);
  expect(screen.queryByText(fa.common.saved)).not.toBeInTheDocument();
});

it("allows a city to be replaced at the twenty-city limit", () => {
  show(
    company(
      false,
      Array.from({ length: 20 }, (_, index) => "location-" + index),
    ),
    "fa",
  );
  const next = screen.getByRole("checkbox", { name: "قم" });
  expect(next).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: "location-0" }));
  expect(next).toBeEnabled();
});

const people = [
  { user_id: "owner", name: "Mina", role: "owner" as const, verification_method: "work_email" },
  { user_id: "member", name: "Arya", role: "editor" as const, verification_method: null },
];

it("offers no role or delete action on the current user's own row", () => {
  show(<MembersManager companyId="c3" members={people} self="owner" candidates={[]} />);
  const row = screen.getByRole("row", { name: /Mina/ });
  expect(within(row).queryByRole("button")).not.toBeInTheDocument();
  expect(screen.getByText(en.employer.noOneToAdd)).toBeVisible();
});

it("updates only the selected reviewer after the API accepts it and waits for a separate delete", async () => {
  const { api, payload, reject, accept } = show(
    <MembersManager companyId="c3" members={people} self="owner" candidates={[]} />,
  );
  reject();
  click(en.employer.makeOwner);
  await screen.findByText("A newer edit exists");
  expect(refresh).not.toHaveBeenCalled();
  accept();
  click(en.employer.makeOwner);
  await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
  expect(api.mock.calls[1]![0]).toBe("/api/bff/employer/companies/c3/members/member");
  expect(payload(1)).toEqual({ role: "owner" });
  accept();
  click(en.common.delete);
  await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2));
  expect(api.mock.calls[2]![1].method).toBe("DELETE");
});

it("requires a selected person, sends their explicit role and clears the picker after confirmation", async () => {
  const { api, accept, payload } = show(
    <MembersManager companyId="c3" members={people} self="owner" candidates={[{ user_id: "writer", name: "Mona" }]} />,
  );
  const button = screen.getByRole("button", { name: en.employer.addMember });
  expect(button).toBeDisabled();
  const field = screen.getByRole("combobox");
  type(field, "writer");
  fireEvent.click(screen.getByRole("radio", { name: en.employer.owner }));
  accept();
  fireEvent.click(button);
  await waitFor(() => expect(field).toHaveValue(""));
  expect(button).toBeDisabled();
  expect(api.mock.calls[0]![0]).toBe("/api/bff/employer/companies/c3/members/writer");
  expect(api.mock.calls[0]![1].method).toBe("PUT");
  expect(payload(0)).toEqual({ role: "owner" });
});
