import { screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { PROPOSALS } from "../../test/proposals";
import { renderWithSession } from "../../test/utils";
import { ProposalsTable } from "./ProposalsTable";

const DESK = {
  service_id: "S-SD",
  who_travels: "staff",
  visit_length_min: "45",
  uses_places: "false",
  uses_staff_hours: "true",
  uses_opening_hours: "true",
};

it("shows where a service configuration comes from, or that its source was not sent (#122)", () => {
  const service = (row_no: number, source: string) => ({
    row_no,
    kind: "services" as const,
    row: DESK,
    source,
    range: null,
    package_row: null,
    package_range: null,
    hub_row: null,
    hub_range: null,
    conflict: false,
    resolution: null,
  });
  renderWithSession(
    <ProposalsTable
      proposals={{ ...PROPOSALS, rows: [service(1, "Decision 12"), service(2, "")] }}
    />,
  );
  const [, sent, kept] = within(screen.getByTestId("proposals")).getAllByRole("row");
  expect(sent).toHaveTextContent("Decision 12");
  expect(kept).toHaveTextContent("Its source was not sent.");
});
