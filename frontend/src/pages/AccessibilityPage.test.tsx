import type { Feature } from "geojson";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BETTER_ARM, MIDDLE, WORSE_ARM } from "../map/styles";
import { MapRecorder, indicator, run } from "../test/results";
import { renderWithSession, stubApi } from "../test/utils";
import { AccessibilityPage } from "./AccessibilityPage";

const recorder = vi.hoisted(() => ({ current: null as MapRecorder | null }));

vi.mock("../map/MapView", () => ({
  MapView: ({ label, layers }: { label: string; layers: never[] }) => {
    recorder.current?.record(label, layers);
    return <div data-testid="map" aria-label={label} />;
  },
}));

const RUN = run(
  "r1",
  [
    indicator("accessibility_walk", "coverage"),
    indicator("accessibility_car", "coverage"),
    indicator("accessibility_staff", "coverage"),
  ],
  {
    model_id: "paper1-service-gap",
    diagnostic: false,
    all_residents: true,
    diagnostics: {
      throughput_warnings: [
        { facility_id: "F1", service_id: "S-SD", throughput_week: 120, share_of_draws: 0.004 },
      ],
    },
  },
);
const CATALOG = {
  groups: [{ group_id: "G1", name: "Older people" }],
  services: [
    { service_id: "S-SD", name: "Social services desk", service_unit: "appointment" },
    { service_id: "S-HC", name: "Home care" },
  ],
};
const UNITS = {
  type: "FeatureCollection",
  features: ["A1", "A2", "A3"].map((id) => ({
    type: "Feature",
    id,
    properties: { name: `Unit ${id}` },
    geometry: null,
  })),
};
const FACILITIES = {
  type: "FeatureCollection",
  features: ["F1", "F2"].map((id) => ({
    type: "Feature",
    id,
    properties: {
      name: `Facility ${id}`,
      services: { "S-SD": { sources: { staff: "regulatory", opening_hours: "facility_data" } } },
    },
    geometry: null,
  })),
};

function result(unit: string, indicatorId: string, service: string, median: number) {
  return {
    unit_id: unit,
    unit_name: `Unit ${unit}`,
    group_id: "ALL",
    service_id: service,
    time_label: "static",
    indicator: indicatorId,
    mean: median,
    median,
    low: median - 0.1,
    high: median + 0.2,
    baseline: null,
    edge_effect_warning: false,
  };
}

function category(unit: string, indicatorId: string, service: string, c: string) {
  return {
    unit_id: unit,
    group_id: "ALL",
    service_id: service,
    indicator: indicatorId,
    category: c,
    p_below_70: c === "below_70" ? 0.8 : 0.1,
    p_70_to_90: c === "70_to_90" ? 0.8 : 0.1,
    p_at_least_90: c === "at_least_90" ? 0.8 : 0.1,
  };
}

const feature = (id: string) =>
  ({ type: "Feature", id, properties: {}, geometry: null }) as unknown as Feature;
const cells = (row: HTMLElement) =>
  within(row)
    .getAllByRole("cell")
    .map((c) => c.textContent);
const MAP = "Accessibility map: Social services desk, All residents";

describe("AccessibilityPage", () => {
  beforeEach(() => {
    recorder.current = new MapRecorder();
    stubApi({
      "GET /runs/r1": () => RUN,
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/layers/facilities": () => FACILITIES,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [
        result("A1", "accessibility_walk", "S-SD", 0),
        result("A2", "accessibility_walk", "S-SD", 0.8),
        result("A3", "accessibility_walk", "S-SD", 1.3),
        result("A1", "accessibility_car", "S-SD", 1.31),
        result("A1", "accessibility_staff", "S-HC", 0.86),
      ],
      "GET /runs/r1/tables/coverage_categories": () => [
        category("A1", "accessibility_walk", "S-SD", "below_70"),
        // The most likely category comes from the draws, not from the median (0.8 here).
        category("A2", "accessibility_walk", "S-SD", "below_70"),
        category("A3", "accessibility_walk", "S-SD", "at_least_90"),
        category("A1", "accessibility_car", "S-SD", "at_least_90"),
        category("A1", "accessibility_staff", "S-HC", "70_to_90"),
      ],
      "GET /runs/r1/tables/facility_coverage": () => [
        {
          facility_id: "F1",
          service_id: "S-SD",
          reached: true,
          median: 0.86,
          low: 0.7,
          high: 1.1,
          category: "70_to_90",
        },
        { facility_id: "F2", service_id: "S-SD", reached: false, median: null, category: null },
      ],
      "GET /runs/r1/tables/capacity": () => [
        {
          facility_id: "F1",
          service_id: "S-SD",
          source: "bottleneck_rule",
          level: "regulatory",
          bottleneck: "opening_hours",
          bottleneck_share: 0.69,
        },
      ],
      "GET /runs/r1/tables/nearest_facility": () => [
        {
          unit_id: "A1",
          service_id: "S-SD",
          mode: "walk",
          facility_id: "F1",
          outward_min: 30,
          return_min: 31,
        },
        {
          unit_id: "A1",
          service_id: "S-SD",
          mode: "car",
          facility_id: "F1",
          // Traffic and parking vary by draw (OQ-53, #204): median and 5–95 % range.
          nearest_share: 0.8,
          outward_min: 8.4,
          outward_low_min: 6.2,
          outward_high_min: 12.6,
          return_min: 4,
          return_low_min: 3.8,
          return_high_min: 4.3,
        },
      ],
    });
  });

  it("tints each unit by the category the backend gives, with the value written on it", async () => {
    renderWithSession(<AccessibilityPage />, {
      path: "/runs/r1/accessibility",
      route: "/runs/:runId/accessibility",
    });
    expect(await screen.findByRole("heading", { name: "Accessibility maps" })).toBeVisible();
    const maps = recorder.current;
    if (!maps) throw new Error("no recorder");
    const [units] = maps.layers(MAP);
    expect(units?.style?.(feature("A1")).fillColor).toBe(WORSE_ARM[0]);
    expect(units?.style?.(feature("A2")).fillColor).toBe(WORSE_ARM[0]);
    expect(units?.style?.(feature("A3")).fillColor).toBe(BETTER_ARM[0]);
    expect(units?.label?.(feature("A3"))).toBe("130 %");
    const table = screen.getByTestId("access-units");
    expect(cells(within(table).getByRole("row", { name: /Unit A2/ }))).toEqual([
      "Unit A2",
      "80 % (most likely 70 %–100 %)",
      "below 70 % (worse)",
    ]);
    expect(screen.getByTestId("access-legend")).toHaveTextContent(
      "Facility coverage is the same for every group and mode.",
    );
    expect(MIDDLE).toBe("#F0F0F0");
  });

  it("rings facilities by their own coverage and says when no demand reaches one", async () => {
    renderWithSession(<AccessibilityPage />, {
      path: "/runs/r1/accessibility",
      route: "/runs/:runId/accessibility",
    });
    const table = await screen.findByTestId("access-facilities");
    expect(cells(within(table).getByRole("row", { name: /Facility F1/ }))).toEqual([
      "Facility F1",
      "86 % (most likely 70 %–110 %)",
      "70–90 %",
    ]);
    expect(within(table).getByRole("row", { name: /Facility F2/ })).toHaveTextContent(
      "no demand reaches it",
    );
    const facilities = recorder.current?.layers(MAP)[1];
    expect(facilities?.icon?.(feature("F1")).options.html).toContain("!");
    expect(facilities?.icon?.(feature("F2")).options.html).toContain("dashed");
  });

  it("shows the nearest facility both ways in the details of a unit", async () => {
    renderWithSession(<AccessibilityPage />, {
      path: "/runs/r1/accessibility",
      route: "/runs/:runId/accessibility",
    });
    await screen.findByTestId("access-units");
    const [units] = recorder.current?.layers(MAP) ?? [];
    units?.onSelect?.(feature("A1"));
    const details = await screen.findByTestId("access-details");
    expect(await within(details).findByText(/Most likely category: below 70 %/)).toBeVisible();
    expect(details).toHaveTextContent(
      "On foot: nearest facility Facility F1, 30 min there, 31 min back",
    );
    expect(details).toHaveTextContent(
      "By car: nearest facility Facility F1, 8 min (6–13) there, 4 min back " +
        "(the nearest in 80 % of the draws)",
    );
  });

  it("says what limits a facility's capacity, the sources and the warning (#77)", async () => {
    renderWithSession(<AccessibilityPage />, {
      path: "/runs/r1/accessibility",
      route: "/runs/:runId/accessibility",
    });
    await screen.findByTestId("access-units");
    const facilities = () => recorder.current?.layers(MAP)[1];
    facilities()?.onSelect?.(feature("F1"));
    const capacity = await screen.findByTestId("facility-capacity");
    expect(capacity).toHaveTextContent("Limited by opening hours in 69 % of the draws.");
    expect(capacity).toHaveTextContent("Least reliable source among the inputs used: regulatory");
    expect(capacity).toHaveTextContent(
      "Sources of the inputs: staff: regulatory data, opening hours: facility data.",
    );
    expect(within(capacity).getByTestId("throughput-warning")).toHaveTextContent(
      "delivers 120 appointments per week, more than its capacity in <1 % of the draws",
    );
    facilities()?.onSelect?.(feature("F2"));
    expect(await screen.findByRole("heading", { name: "Facility F2" })).toBeVisible();
    expect(screen.queryByTestId("facility-capacity")).not.toBeInTheDocument();
  });

  it("offers only the staff's fastest way for a staff-travel service", async () => {
    renderWithSession(<AccessibilityPage />, {
      path: "/runs/r1/accessibility",
      route: "/runs/:runId/accessibility",
    });
    await screen.findByTestId("access-units");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Service" }), "S-HC");
    const mode = screen.getByRole("combobox", { name: "Mode" });
    expect(
      within(mode)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Staff travel, fastest way"]);
    expect(cells(screen.getByRole("row", { name: /Unit A1/ }))[1]).toBe(
      "86 % (most likely 76 %–106 %)",
    );
  });
});
