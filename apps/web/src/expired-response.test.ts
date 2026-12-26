// @vitest-environment node
import { afterEach, expect, it, vi } from "vitest";
import { call } from "./lib/api";
import { requireSession } from "./lib/session";

const from = "x-resana-return-to";
const destination = "/fa/contribute?view=list&filter=1";
const hints = new Headers();
vi.mock("server-only", () => ({}));
vi.mock("next-intl/server", () => ({ getLocale: async () => "fa" }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(url);
  },
}));
vi.mock("next/headers", () => ({
  cookies: async () => ({ get: () => ({ value: "unusable" }) }),
  headers: async () => hints,
}));
vi.mock("./lib/env", () => ({
  env: () => ({ API_INTERNAL_URL: "http://private.test" }),
}));

afterEach(() => {
  hints.delete(from);
  vi.unstubAllGlobals();
});

async function read() {
  return (await call("/v1/me", { auth: true })).status;
}

it("recovers a private link only for a rejected session", async () => {
  vi.stubGlobal("fetch", async () => new Response(null, { status: 401 }));
  expect(await read()).toBe(401);
  hints.set(from, destination);
  const target = "/api/auth/login?" + new URLSearchParams({ returnTo: destination }).toString();
  await expect(read()).rejects.toThrow(target);
  await expect(requireSession()).rejects.toThrow(target);
  vi.stubGlobal("fetch", async () => new Response(null, { status: 403 }));
  expect(await read()).toBe(403);
});
