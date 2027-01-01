import { expect, it } from "vitest";
import { bandText, day, money, monthLabel, range, typedNumber } from "./format";

it("shows cents on salary amounts and both ends of a range", () => {
  expect(money(207505, "USD", "en")).toBe("2,075.05 USD");
  expect(money(123450, "EUR", "fa")).toBe("۱٬۲۳۴٫۵۰ EUR");
  expect(range(120010, 120099, "EUR", "en")).toBe("1,200.10 – 1,200.99 EUR");
  expect(money(210000, "USD", "en")).toBe("2,100 USD");
});

it("uses a singular upper bound for a short interview without changing ranges or rates", () => {
  expect(bandText("<1w", "en")).toBe("under 1 week");
  expect(bandText("<1m", "en")).toBe("under 1 month");
  expect(bandText("<1%", "en")).toBe("under 1%");
  expect(bandText("1-2w", "en")).toBe("1 to 2 weeks");
  expect(bandText("<1w", "fa")).toBe("کمتر از ۱ هفته");
});

it("writes days and months as people of the page's language do", () => {
  expect(day("2027-12-25T10:00:00Z", "fa")).toMatch(/۱۴۰۶/);
  expect(day("2027-12-25T10:00:00Z", "fa")).not.toMatch(/[0-9]/);
  expect(day("2027-12-25", "en")).toBe("25 Dec 2027");
  expect(monthLabel("1405-10", "fa")).toBe("دی ۱۴۰۵");
  expect(monthLabel("1405-10", "en")).toBe("Dey 1405");
  expect(monthLabel("1405-13", "en")).toBe("1405-13");
});

it("shows a typed number in the page's digits and keeps thousands apart, however it was typed", () => {
  for (const typed of ["65000000", "۶۵۰۰۰۰۰۰", "65,000,000", "۶۵٬۰۰۰٬۰۰۰"]) {
    expect(typedNumber(typed, "fa")).toBe("۶۵٬۰۰۰٬۰۰۰");
    expect(typedNumber(typed, "en")).toBe("65,000,000");
  }
  expect(typedNumber("42.5", "fa")).toBe("۴۲.۵");
  expect(typedNumber("۴۲ میلیون", "fa")).toBe("۴۲ میلیون");
  expect(typedNumber("", "fa")).toBe("");
});
