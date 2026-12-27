import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, it } from "vitest";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { BENEFITS } from "./pay-parts";

it("offers exactly the benefits the API accepts, each with a name in both languages", () => {
  const source = readFileSync(path.resolve(process.cwd(), "../api/src/shafaf_api/schemas/salary.py"), "utf8");
  const listed = /BENEFITS = \(([^)]*)\)/.exec(source)?.[1] ?? "";
  const names = BENEFITS.map(([name]) => name).sort();
  expect(names).toEqual([...listed.matchAll(/"(\w+)"/g)].map((m) => m[1]).sort());
  for (const messages of [en, fa]) expect(Object.keys(messages.form.benefit).sort()).toEqual(names);
});
