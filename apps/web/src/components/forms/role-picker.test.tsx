import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { EntityPicker } from "./role-picker";

const transport = vi.fn<typeof fetch>();
const selected = vi.fn();
const first = { id: "c_1", slug: "one", name_en: "One", name_fa: "اول", size_band: "10-19" };
const second = { id: "c_2", slug: "two", name_fa: "دوم" };
const role = { id: "r_1", slug: "role", title_en: "Designer", title_fa: "طراح" };
const box = () => screen.getByRole("combobox");
const enter = (text: string) => fireEvent.change(box(), { target: { value: text } });
const press = (key: string) => fireEvent.keyDown(box(), { key });
const search = async () => act(async () => vi.advanceTimersByTimeAsync(185));

beforeEach(() => {
  vi.useFakeTimers();
  selected.mockClear();
  transport.mockReset();
  vi.stubGlobal("fetch", transport);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("keeps only the companies for the current phrase even if the earlier response arrives last", async () => {
  const slow = Promise.withResolvers<Response>();
  transport.mockReturnValueOnce(slow.promise).mockResolvedValueOnce(Response.json({ items: [second] }));
  render(<EntityPicker kind="companies" locale="en" value={null} onChange={selected} />);
  enter("old");
  await search();
  enter("new + ع");
  await search();
  expect(transport.mock.calls[1]![0]).toBe("/api/bff/companies?q=new%20%2B%20%D8%B9&limit=8");
  expect(screen.getByRole("option")).toHaveTextContent("دوم");
  await act(async () => slow.resolve(Response.json({ items: [first] })));
  expect(screen.getByRole("option")).toHaveTextContent("دوم");
  enter("different");
  expect(screen.queryByRole("option")).toBeNull();
  press("Enter");
  expect(selected).not.toHaveBeenCalled();
});

it("does not fetch partial input during composition and offers keyboard selection in Persian", async () => {
  transport.mockResolvedValue(Response.json({ items: [first, second] }));
  render(<EntityPicker kind="companies" locale="fa" value={null} onChange={selected} />);
  act(() => {
    box().focus();
  });
  fireEvent.compositionStart(box());
  enter("آزمون");
  await search();
  expect(transport).not.toHaveBeenCalled();
  fireEvent.compositionEnd(box());
  await search();
  expect(box()).toHaveAttribute("aria-expanded", "true");
  press("ArrowUp");
  expect(screen.getByRole("option", { selected: true })).toHaveTextContent("دوم");
  press("ArrowDown");
  const active = screen.getByRole("option", { selected: true });
  expect(active).toHaveTextContent("اول");
  expect(box()).toHaveAttribute("aria-activedescendant", active.id);
  fireEvent.keyDown(box(), { key: "Enter", isComposing: true });
  expect(selected).not.toHaveBeenCalled();
  press("Escape");
  expect(screen.queryByRole("listbox")).toBeNull();
  expect(box()).toHaveFocus();
  press("ArrowDown");
  press("Enter");
  expect(selected).toHaveBeenCalledExactlyOnceWith({ id: "c_1", slug: "one", label: "اول", size_band: "10-19" });
  expect(box()).toHaveValue("اول");
  expect(box()).toHaveAttribute("aria-expanded", "false");
  expect(box()).not.toHaveAttribute("aria-activedescendant");
});

it("clears the previous selection before searching and chooses the role by pointer", async () => {
  transport.mockResolvedValue(Response.json({ items: [role] }));
  const { rerender } = render(
    <EntityPicker kind="roles" locale="en" value={{ id: "old", slug: "old", label: "Earlier" }} onChange={selected} />,
  );
  expect(box()).toHaveValue("Earlier");
  enter("D");
  expect(selected).toHaveBeenCalledWith(null);
  rerender(<EntityPicker kind="roles" locale="en" value={null} onChange={selected} />);
  await search();
  expect(transport).not.toHaveBeenCalled();
  enter("Des");
  await search();
  const option = screen.getByRole("option");
  fireEvent.mouseDown(option);
  fireEvent.click(option);
  expect(selected).toHaveBeenLastCalledWith({ id: "r_1", slug: "role", label: "Designer" });
  expect(box()).toHaveValue("Designer");
});
