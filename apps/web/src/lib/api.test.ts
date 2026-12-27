import { afterEach, expect, it, vi } from "vitest";

const connection = vi.fn(async () => undefined);
vi.mock("next/server", () => ({ connection }));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => undefined }) }));
vi.mock("./env", () => ({ env: () => ({ API_INTERNAL_URL: "http://api.test", REVALIDATE_SECONDS: 300 }) }));
const { call } = await import("./api");

const answer = (status: number) =>
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response("{}", { status, headers: { "content-type": "application/json" } })),
  );
afterEach(() => {
  vi.unstubAllGlobals();
  connection.mockClear();
});

it("never lets a page be stored whose public read failed, so that a build without an API leaves no empty list behind", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init: { next?: unknown }) => {
      delete init.next; // as Next's own fetch does
      throw new Error("no API at build time");
    }),
  );
  expect((await call("/v1/roles")).status).toBe(503);
  answer(500);
  await call("/v1/roles");
  answer(429);
  await call("/v1/roles");
  expect(connection).toHaveBeenCalledTimes(3);
});

it("lets pages with an answer be stored, also when the answer is that a thing does not exist", async () => {
  answer(200);
  await call("/v1/roles");
  answer(404);
  await call("/v1/roles/none");
  expect(connection).not.toHaveBeenCalled();
});

it("keeps an offline salary directory distinct from a successful empty search", async () => {
  const { loadDirectory } = await import("./data");
  answer(503);
  await expect(loadDirectory()).rejects.toMatchObject({ status: 503 });
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({ items: [] })),
  );
  expect(await loadDirectory()).toEqual([]);
});

it("rejects a company move outside the product", async () => {
  const { unwrap } = await import("./api");
  for (const location of ["https://other.example", "/v1//other.example", "/v1/companies/../../outside"]) {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(null, { status: 301, headers: { location } })),
    );
    const result = await call("/v1/companies/old");
    expect(() => unwrap(result)).toThrow("502");
  }
});
