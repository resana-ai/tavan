import { expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { AssessmentPlanner } from "./workbench";

it("totals the selected tests and removes them", () => {
  render(
    <AssessmentPlanner
      fa={false}
      tests={[
        {
          id: "x",
          slug: "writing",
          duration_min: 40,
          question_count: 12,
          price_irr: 3000,
          title_fa: "نوشتن",
          title_en: "Writing",
        },
      ]}
    />,
  );
  fireEvent.change(screen.getAllByRole("combobox")[0]!, { target: { value: "x" } });
  expect(screen.getByText("300 toman")).toBeTruthy();
  expect(screen.getAllByText("40 min")).toHaveLength(2);
  fireEvent.click(screen.getByRole("button", { name: "Remove Writing" }));
  expect(screen.queryByText("Save plan")).toBeNull();
});
