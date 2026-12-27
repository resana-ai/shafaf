import { expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { annual, OfferComparison } from "./workbench";
it("compares commute-adjusted income with Persian digits and swaps offers", () => {
  expect(annual({ salary: "۴۲ میلیون", cost: "2m", bonus: "۱۰ میلیون" })).toBe(490000000);
  render(<OfferComparison fa={false} />);
  const fields = screen.getAllByLabelText("Monthly take-home");
  fireEvent.change(fields[0]!, { target: { value: "40m" } });
  fireEvent.change(fields[1]!, { target: { value: "45m" } });
  expect(screen.getByText("+5,000,000 toman")).toBeTruthy();
  fireEvent.click(screen.getByText("Swap"));
  expect(screen.getByText("-5,000,000 toman")).toBeTruthy();
});
