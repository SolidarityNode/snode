import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { UNCERTAINTY, valueColours } from "../map/styles";
import { CATALOG, MapRecorder, UNITS, indicator, run } from "../test/results";
import { renderWithSession, stubApi } from "../test/utils";
import { ComparePage } from "./ComparePage";

const recorder = vi.hoisted(() => ({ current: null as MapRecorder | null }));

vi.mock("../map/MapView", () => ({
  MapView: ({ label, layers }: { label: string; layers: never[] }) => {
    recorder.current?.record(label, layers);
    return <div data-testid="map" aria-label={label} />;
  },
}));

function row(unit: string, a: number, b: number) {
  return {
    unit_id: unit,
    unit_name: `Unit ${unit}`,
    group_id: "G1",
    service_id: "S1",
    indicator: "x",
    a: { mean: a, median: a, low: a - 0.5, high: a + 0.5 },
    b: { mean: b, median: b, low: b - 1, high: b + 1 },
    difference: a - b,
    difference_kind: "medians",
    changed: a !== b,
    edge_effect_warning: false,
  };
}

function stub(unit: string, crossDataVersion: boolean) {
  const ind = [indicator("x", unit)];
  stubApi({
    "GET /runs/a/compare": () => ({
      run_a: run("a", ind),
      run_b: run(
        "b",
        ind,
        crossDataVersion ? { data_version_id: 2, package_version: "1.1.0" } : {},
      ),
      rows: [row("U1", 2, 2), row("U2", 1, 10)],
      label: crossDataVersion ? "data 1.0.0 vs 1.1.0" : "scenario vs baseline",
      other_differences: [],
      not_paired: crossDataVersion ? ["data_version"] : [],
      cross_data_version: crossDataVersion,
    }),
    "GET /data-versions/1/layers/spatial_units": () => UNITS,
    "GET /data-versions/1/catalog": () => CATALOG,
  });
}

function show() {
  renderWithSession(<ComparePage />, { path: "/runs/a/compare", route: "/runs/:runId/compare" });
}

describe("ComparePage", () => {
  beforeEach(() => {
    recorder.current = new MapRecorder();
  });

  it.each([false, true])(
    "colours both maps with one shared scale and one legend (cross data version: %s)",
    async (cross) => {
      stub("min", cross);
      show();
      const legends = await screen.findAllByTestId("shared-legend");
      expect(legends).toHaveLength(1);
      expect(legends[0]).toHaveTextContent("one colour scale for A and B");
      const maps = recorder.current;
      if (!maps) throw new Error("no recorder");
      // Equal values: equal colours on A and B. The scale spans both runs (1 … 10), so B's 10 is
      // the darkest class and A's 1 the lightest.
      expect(maps.fill("A: Scenario a", "U1")).toBe(maps.fill("B: Scenario b", "U1"));
      expect(maps.fill("A: Scenario a", "U2")).toBe(valueColours(null)[0]);
      expect(maps.fill("B: Scenario b", "U2")).toBe(valueColours(null)[4]);
      expect(
        within(legends[0] as HTMLElement).getByText("> 8.2: higher value"),
      ).toBeInTheDocument();
      // The table shows every median with its interval, and names the statistic.
      expect(screen.getAllByText("10 min (most likely 9–11)")).toHaveLength(1);
      expect(
        screen.getByRole("columnheader", {
          name: "A, Scenario a: most likely value (90 % interval)",
        }),
      ).toBeVisible();
      expect(
        screen.getByRole("columnheader", {
          name: "B, Scenario b: most likely value (90 % interval)",
        }),
      ).toBeVisible();
      expect(
        screen.getByRole("columnheader", { name: "Difference A − B: A compared with B" }),
      ).toBeVisible();
      const tooltip = maps.layers("A: Scenario a")[0]?.tooltip?.({
        type: "Feature",
        id: "U2",
        properties: {},
        geometry: { type: "Point", coordinates: [0, 0] },
      });
      expect(tooltip).toBe("Unit U2, 1 min (most likely 0.5–1.5)");
    },
  );

  it.each([
    ["gaussian", [], "the difference shows how much the results depend on the shape"],
    [
      "gaussian",
      ["parameter_set", "seed"],
      "differ in: parameter set, random seed. So the difference does not come from the shape",
    ],
    ["cutoff", [], "Both runs use the plain cut-off"],
  ])("explains a pair with the plain cut-off (B: %s, also %j; #81)", async (form, other, text) => {
    const ind = [indicator("x", "min")];
    stubApi({
      "GET /runs/a/compare": () => ({
        run_a: run("a", ind, { w_form: "cutoff" }),
        run_b: run("b", ind, { w_form: form }),
        rows: [row("U1", 2, 2)],
        label: "same data",
        other_differences: other,
        not_paired: form === "cutoff" ? other : ["weight_form", ...other],
        cross_data_version: false,
      }),
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
    });
    show();
    const note = await screen.findByTestId("compare-weight-form");
    expect(note).toHaveTextContent(text);
    if (other.length > 0) expect(note).not.toHaveTextContent("depend on the shape");
    expect(
      screen.getByRole("columnheader", { name: /^A, Scenario a \(plain cut-off\): / }),
    ).toBeVisible();
  });

  it("names the group and service in the table caption, not their codes", async () => {
    stub("min", false);
    show();
    const table = await screen.findByTestId("compare-table");
    const caption = within(table).getByText(/for the group/);
    expect(caption).toHaveTextContent("for the group Group 1, service Service 1");
    expect(caption).not.toHaveTextContent("G1");
  });

  it("uses a fixed 0–1 scale labelled as a probability", async () => {
    stub("probability", false);
    show();
    const legend = await screen.findByTestId("shared-legend");
    expect(legend).toHaveTextContent("probability, most likely value (fixed scale 0–1)");
    expect(within(legend).getByText("≤ 0.2: lower value")).toBeInTheDocument();
    expect(within(legend).getByText("> 0.8: higher value")).toBeInTheDocument();
    // The legend says how to read the colours (#252): this indicator has no direction.
    expect(within(legend).getByText(/Colour shows the value: the darker the grey/)).toBeVisible();
    // The difference map's title says what it shows; this indicator has no better or worse.
    expect(
      screen.getByRole("heading", { name: "Where A is higher or lower than B" }),
    ).toBeVisible();
  });

  it("switches both maps to the shared interval-width scale", async () => {
    stub("min", false);
    show();
    await screen.findByTestId("shared-legend");
    await userEvent.click(screen.getByLabelText(/Uncertainty/));
    expect(screen.getByTestId("shared-legend")).toHaveTextContent(
      "how wide the range is (90 % interval",
    );
    const maps = recorder.current;
    if (!maps) throw new Error("no recorder");
    // A's intervals are 1 wide, B's 2 wide: lightest and darkest class of one shared scale.
    expect(maps.fill("A: Scenario a", "U1")).toBe(UNCERTAINTY[0]);
    expect(maps.fill("B: Scenario b", "U1")).toBe(UNCERTAINTY[4]);
  });

  it("shows the nearest facility and route of a clicked unit, each map with its own run (#254)", async () => {
    const ind = [indicator("travel_time_walk_min", "min")];
    const route = (facility: string, name: string, minutes: number, edges: string[]) => ({
      facility_id: facility,
      facility_name: name,
      travel_time_min: minutes,
      edge_ids: edges,
    });
    const at = (r: ReturnType<typeof row>) => ({ ...r, indicator: "travel_time_walk_min" });
    const { calls } = stubApi({
      "GET /runs/a/compare": () => ({
        run_a: run("a", ind),
        run_b: run("b", ind),
        rows: [at(row("U1", 66, 30)), at(row("U2", 6, 6))],
        label: "scenario vs baseline",
        other_differences: [],
        not_paired: [],
        cross_data_version: false,
      }),
      "GET /runs/a/routes": () => ({
        run_id: "a",
        service_id: "S1",
        mode: "walk",
        units: [
          {
            unit_id: "U1",
            baseline: route("F1", "Centre 1", 30, ["E1", "E2"]),
            scenario: route("F1", "Centre 1", 66, ["E3", "E4"]),
          },
        ],
      }),
      "GET /runs/b/routes": () => ({
        run_id: "b",
        service_id: "S1",
        mode: "walk",
        units: [
          {
            unit_id: "U1",
            baseline: route("F1", "Centre 1", 30, ["E1", "E2"]),
            scenario: route("F1", "Centre 1", 30, ["E1", "E2"]),
          },
        ],
      }),
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
    });
    show();
    await screen.findByTestId("unit-route");
    const maps = recorder.current;
    if (!maps) throw new Error("no recorder");
    // Clicking the unit on map B selects it on every map.
    maps.layers("B: Scenario b")[0]?.onSelect?.({
      type: "Feature",
      id: "U1",
      properties: {},
      geometry: { type: "Point", coordinates: [0, 0] },
    });
    expect(await screen.findByTestId("route-sentence")).toHaveTextContent(
      "Unit U1: in B (Scenario b) the nearest facility that offers Service 1 is Centre 1, 30 min; " +
        "in A (Scenario a), the same facility, 66 min (walking).",
    );
    expect(calls.some((c) => c.path === "/runs/b/routes")).toBe(true);
    for (const label of ["A: Scenario a", "B: Scenario b"]) {
      expect(maps.layers(label).map((l) => l.id)).toContain("route-unit");
    }
    // The map legend explains the route; no colour of the better-to-worse scale is used for it.
    const legend = screen.getByTestId("shared-legend");
    expect(within(legend).getByText("Quickest route to the nearest facility")).toBeVisible();
    expect(within(legend).getByText("Nearest facility that offers the service")).toBeVisible();
    expect(within(legend).getByText("Selected spatial unit")).toBeVisible();
    // Choosing "none" clears the selection.
    await userEvent.selectOptions(screen.getByLabelText("Spatial unit"), "");
    expect(screen.queryByTestId("route-sentence")).toBeNull();
  });
});

describe("ComparePage difference (#43)", () => {
  const compare = (rows: object[], notPaired: string[], extraB = {}) => {
    recorder.current = new MapRecorder();
    const ind = [{ ...indicator("x", "min"), better: "lower" }];
    stubApi({
      "GET /runs/a/compare": () => ({
        run_a: run("a", ind, { samples_state: "available" }),
        run_b: run("b", ind, { samples_state: "available", ...extraB }),
        rows,
        label: "same data",
        other_differences: [],
        not_paired: notPaired,
        cross_data_version: false,
      }),
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
    });
    show();
    return screen.findByTestId("compare-table");
  };
  const drawn = {
    difference: -2,
    difference_low: -5,
    difference_high: 0,
    difference_kind: "draws",
    changed_share: 0.9,
    changed: true,
  };

  it("shows a difference taken in each draw with its range", async () => {
    const table = await compare([{ ...row("U1", 2, 5), ...drawn }], []);
    expect(table).toHaveTextContent("−2 min (most likely between −5 and 0) (better)");
    expect(screen.getByTestId("compare-difference-note")).toHaveTextContent(
      "The two runs use the same draws",
    );
  });

  it.each([
    [["parameter_set"], "The runs also differ in: parameter set."],
    [
      ["data_version", "weight_form", "seed"],
      "The runs also differ in: data version, shape of the access weight, random seed.",
    ],
    [["samples_damaged"], "A samples file failed the integrity check."],
    [["earlier_run"], "run the scenario again."],
  ])("names why there is no range: %j", async (reasons, text) => {
    const table = await compare([row("U1", 2, 5)], reasons);
    expect(table).toHaveTextContent("−3 min (better)");
    const note = screen.getByTestId("compare-difference-note");
    expect(note).toHaveTextContent("between the two most likely values and has no range");
    expect(note).toHaveTextContent(text);
  });

  it("points to Recompute samples of the run whose samples were deleted", async () => {
    await compare([row("U1", 2, 5)], ["samples_deleted"], { samples_state: "deleted" });
    const note = screen.getByTestId("compare-difference-note");
    expect(note).toHaveTextContent("press “Recompute samples” on the page of:");
    const links = within(note).getAllByRole("link");
    expect(links.map((l) => l.getAttribute("href"))).toEqual(["/runs/b"]);
  });

  it("says nothing about exact values", async () => {
    await compare([{ ...row("U1", 2, 5), difference_kind: "exact" }], ["seed"]);
    expect(screen.queryByTestId("compare-difference-note")).toBeNull();
  });
});

describe("ComparePage selected spatial unit (#267)", () => {
  it("shares one unit between the maps and the table, with both values in words", async () => {
    recorder.current = new MapRecorder();
    const gap = [indicator("service_gap", "service units per week")];
    const paper1 = { model_id: "paper1-service-gap", diagnostic: false, all_residents: true };
    const cell = (unit: string, a: number, b: number) => ({
      ...row(unit, a, b),
      group_id: "ALL",
      indicator: "service_gap",
    });
    stubApi({
      "GET /runs/a/compare": () => ({
        run_a: run("a", gap, paper1),
        run_b: run("b", gap, { ...paper1, is_baseline: true }),
        rows: [
          cell("U1", 6, 3),
          cell("U2", 2, 2.1),
          { ...cell("U1", 1, 1), indicator: "accessibility_staff" },
        ],
        label: "scenario vs baseline",
        other_differences: [],
        not_paired: ["parameter_set"],
        cross_data_version: false,
      }),
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => ({
        ...CATALOG,
        services: [{ service_id: "S1", name: "Home care", service_unit: "hour" }],
      }),
    });
    show();
    const table = await screen.findByTestId("compare-table");
    expect(table).toHaveTextContent("for the group All residents");
    const line = (unit: string) => within(table).getByRole("row", { name: new RegExp(unit) });
    // Two sentences when A and B read differently, one when they read the same.
    expect(line("U1")).toHaveTextContent(
      "A: In a typical week, about 6 hours for “Home care” that the residents of Unit U1 would ask for are not covered by the facilities whose staff can reach them.",
    );
    expect(line("U1")).toHaveTextContent("B: In a typical week, about 3 hours");
    expect(line("U2")).toHaveTextContent("A and B: In a typical week, about 2 hours");

    const maps = ["A: Scenario a", "B: Scenario b"];
    const outlined = (map: string) =>
      recorder.current
        ?.layers(map)
        .find((l) => l.id === "route-unit")
        ?.data.features.map((f) => f.id);
    line("U2").focus();
    await userEvent.keyboard("{Enter}");
    for (const map of maps) expect(outlined(map)).toEqual(["U2"]);
    // A click on either map selects the row.
    act(() => {
      recorder.current?.layers("B: Scenario b")[0]?.onSelect?.({
        type: "Feature",
        id: "U1",
        properties: {},
        geometry: { type: "Point", coordinates: [0, 0] },
      });
    });
    expect(line("U1")).toHaveAttribute("aria-selected", "true");
    for (const map of maps) expect(outlined(map)).toEqual(["U1"]);
    const box = screen.getByTestId("selected-unit");
    expect(box).toHaveTextContent("A (Scenario a): 6 hours per week (most likely 5.5–6.5)");
    expect(box).toHaveTextContent("B (Scenario b): 3 hours per week (most likely 2–4)");
  });
});
