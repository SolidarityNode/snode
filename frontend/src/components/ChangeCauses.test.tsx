import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithSession, stubApi } from "../test/utils";
import { ChangeCauses } from "./ChangeCauses";

/** A row of `change_causes` with (median, low, high) per part. */
function row(
  unit: string,
  parts: Record<string, [number, number, number]>,
  extra: Record<string, string> = {},
) {
  const out: Record<string, unknown> = {
    unit_id: unit,
    group_id: "ALL",
    service_id: "S-HC",
    car_access_class: "total",
    who_travels: "residents",
    ...extra,
  };
  for (const name of ["change", "trip", "hours", "capacity", "competition"]) {
    const [median, low, high] = parts[name] ?? [0, 0, 0];
    out[`${name}_median`] = median;
    out[`${name}_low`] = low;
    out[`${name}_high`] = high;
  }
  return out;
}

// The OQ-60 example: A1 gains 0.9 although its trip gets worse; A2 does not change.
const ROWS = [
  row("A1", {
    change: [0.9, 0.4, 2.6],
    trip: [-0.7, -1.5, -0.2],
    hours: [1.6, 0.7, 4.0],
    competition: [1.6, 0.7, 4.0],
  }),
  row("A1", { change: [0.5, 0.2, 1.0] }, { car_access_class: "car" }),
  row("A2", {}),
  row("A3", { change: [2.0, 1.0, 3.0], hours: [2.0, 1.0, 3.0], capacity: [2.0, 1.0, 3.0] }),
];

/** What a new facility gives a spatial unit (OQ-60 amendment, #317). */
function added(id: string, median: number, low: number, high: number) {
  return { facility_id: id, median, low, high };
}

const UNITS = [
  { id: "A1", name: "A1 town" },
  { id: "A2", name: "A2 village" },
  { id: "A3", name: "A3 hill" },
];

function show() {
  renderWithSession(
    <ChangeCauses
      runId="r1"
      group="ALL"
      service="S-HC"
      units={UNITS}
      serviceUnit="hour"
      serviceName="Home care"
    />,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("ChangeCauses", () => {
  it("says why the supply changes, both causes with their direction", async () => {
    stubApi({ "GET /runs/r1/tables/change_causes": () => ROWS });
    show();
    const panel = await screen.findByTestId("change-causes");
    const items = panel.querySelectorAll("li > p");
    // Largest change first; units without a change are left out.
    expect([...items].map((p) => p.textContent)).toEqual([
      "A3 hill: the supply of Home care rises by 2 hours per week (most likely between +1 and +3). Hours per person at the facilities rise (+2).",
      "A1 town: the supply of Home care rises by 0.9 hours per week (most likely between +0.4 and +2.6). The trip to the facilities gets worse (−0.7), but hours per person at the facilities rise (+1.6).",
    ]);
    const details = screen.getAllByText("Details")[1];
    expect(details).toBeDefined();
    if (details) await userEvent.click(details);
    expect(panel).toHaveTextContent("of which competition");
    expect(panel).toHaveTextContent("of which capacityno change");
    expect(panel).toHaveTextContent("+1.6 hours per week (most likely between +0.7 and +4)");
  });

  it("names the staff's trip for staff-travel services, in Greek", async () => {
    localStorage.setItem("sn-lang", "el");
    stubApi({
      "GET /runs/r1/tables/change_causes": () => ROWS.map((r) => ({ ...r, who_travels: "staff" })),
    });
    show();
    const panel = await screen.findByTestId("change-causes");
    expect(panel).toHaveTextContent(
      "A1 town: η προσφορά «Home care» αυξάνεται κατά 0,9 ώρες την εβδομάδα (πιθανότατα από +0,4 έως +2,6). Η διαδρομή του προσωπικού προς τη χωρική μονάδα χειροτερεύει (−0,7), αλλά οι ώρες ανά άνθρωπο στις δομές αυξάνονται (+1,6).",
    );
  });

  it("names a new facility as a cause of its own, first, with a line in the details", async () => {
    const a5 = {
      ...row("A1", { change: [4.5, 2, 7], hours: [0.5, 0, 1], competition: [0.5, 0, 1] }),
      new_facility_median: 4,
      new_facility_low: 2,
      new_facility_high: 6,
      new_facilities: [added("F-NEW", 4, 2, 6)],
    };
    stubApi({ "GET /runs/r1/tables/change_causes": () => [a5] });
    show();
    const panel = await screen.findByTestId("change-causes");
    expect(panel.querySelector("li > p")).toHaveTextContent(
      "The new facility F-NEW adds (+4), and hours per person at the facilities rise (+0.5).",
    );
    expect(panel).not.toHaveTextContent("The trip to the facilities gets");
    expect(screen.getByRole("row", { name: /new facility F-NEW/, hidden: true })).toHaveTextContent(
      "+4 hours per week (most likely between +2 and +6)",
    );
  });

  it("names several new facilities in one clause and leaves out one that gives nothing", async () => {
    localStorage.setItem("sn-lang", "el");
    const a5 = {
      ...row("A1", { change: [5, 3, 8], trip: [-1, -2, -0.5] }),
      new_facility_median: 6,
      new_facility_low: 4,
      new_facility_high: 9,
      new_facilities: [added("F-NEW", 4, 2, 6), added("F-NEW2", 2, 1, 3), added("F-FAR", 0, 0, 0)],
    };
    stubApi({ "GET /runs/r1/tables/change_causes": () => [a5] });
    show();
    const panel = await screen.findByTestId("change-causes");
    expect(panel).toHaveTextContent(
      "Οι νέες δομές F-NEW, F-NEW2 προσθέτουν (+6), αλλά η διαδρομή προς τις δομές χειροτερεύει (−1).",
    );
    expect(panel).not.toHaveTextContent("F-FAR");
  });

  it("is left out for a run without causes", async () => {
    const { calls } = stubApi({});
    show();
    await vi.waitFor(() => {
      expect(calls).toHaveLength(1);
    });
    expect(screen.queryByTestId("change-causes")).toBeNull();
  });
});
