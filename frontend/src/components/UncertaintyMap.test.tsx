import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Feature } from "geojson";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MapRecorder, CATALOG, UNITS, indicator, run } from "../test/results";
import { renderWithSession, stubApi } from "../test/utils";
import { UNCERTAINTY, NOT_REPORTED } from "../map/styles";
import { RunPage } from "../pages/RunPage";

/** The uncertainty map of the gap ratio (Spec 01 R31, §15.5; #83), on the page of a run. */

const recorder = vi.hoisted(() => ({ current: null as MapRecorder | null }));

vi.mock("../map/MapView", () => ({
  MapView: ({ label, layers }: { label: string; layers: never[] }) => {
    recorder.current?.record(label, layers);
    return <div data-testid="map" aria-label={label} />;
  },
}));

const MAP = "Map of how wide the range is, per spatial unit of the municipality";
const RATIO = "Service gap ratio (share of demand left unmet)";

function row(unit: string, id: string, values: [number, number, number] | null, group = "ALL") {
  const [median, low, high] = values ?? [null, null, null];
  return {
    unit_id: unit,
    unit_name: `Unit ${unit}`,
    group_id: group,
    service_id: "S1",
    time_label: "static",
    indicator: id,
    mean: median,
    median,
    low,
    high,
    baseline: null,
    edge_effect_warning: false,
  };
}

const PAPER1 = run(
  "r1",
  [indicator("service_gap", "service units per week"), indicator("service_gap_ratio", "share")],
  { model_id: "paper1-service-gap", diagnostic: false, all_residents: true, is_baseline: true },
);

function show(rows: ReturnType<typeof row>[], shown = PAPER1) {
  recorder.current = new MapRecorder();
  stubApi({
    "GET /runs/r1": () => shown,
    "GET /runs": () => [shown],
    "GET /data-versions/1/layers/spatial_units": () => UNITS,
    "GET /data-versions/1/catalog": () => CATALOG,
    "GET /runs/r1/results": () => rows,
    "GET /runs/r1/tables/unit_changes": () => [],
  });
  renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
}

function maps(): MapRecorder {
  if (!recorder.current) throw new Error("no recorder");
  return recorder.current;
}

// U1 is large: its gap has the widest range in hours. U2 is small, and knows least which share of
// its demand is left unmet.
const ROWS = [
  row("U1", "service_gap", [10, 0, 50]),
  row("U2", "service_gap", [4, 1, 9]),
  row("U1", "service_gap_ratio", [0.1, 0, 0.5]),
  row("U2", "service_gap_ratio", [0.5, 0, 0.8]),
  // Another group must not change the map.
  row("U1", "service_gap_ratio", [0.5, 0, 1], "G1"),
];

describe("uncertainty map of a Paper 1 run", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("shows the range of the gap ratio, whatever indicator is chosen", async () => {
    show(ROWS);
    expect(await screen.findByRole("combobox", { name: "Indicator" })).toHaveValue("service_gap");
    await userEvent.click(screen.getByLabelText(/^Uncertainty/));

    expect(maps().fill(MAP, "U1")).toBe(UNCERTAINTY[0]);
    expect(maps().fill(MAP, "U2")).toBe(UNCERTAINTY[4]); // 0.8 against 0.5: the widest stands out
    const legend = screen.getByTestId("uncertainty-legend");
    expect(legend).toHaveTextContent(
      `Uncertainty of ${RATIO}: how wide the range is (90 % interval, a share from 0 to 1)`,
    );
    expect(legend).toHaveTextContent("≤ 0.56");
    expect(
      maps()
        .layers(MAP)[0]
        ?.tooltip?.({ type: "Feature", id: "U2", properties: {} } as unknown as Feature),
    ).toBe("Unit U2: 0.5 (most likely 0–0.8) · width of the 90 % interval: 0.8");
  });

  it("names the widest and the narrowest range in words", async () => {
    show(ROWS);
    await userEvent.click(await screen.findByLabelText(/^Uncertainty/));
    const words = screen.getByTestId("uncertainty-words");
    expect(words).toHaveTextContent("It does not mean that the value is higher.");
    expect(words).toHaveTextContent(
      "Widest range: Unit U2, 0.5 (most likely 0–0.8), width 0.8. Narrowest range: Unit U1, 0.1 (most likely 0–0.5), width 0.5.",
    );
  });

  it("can show the range of the chosen indicator instead", async () => {
    show(ROWS);
    await userEvent.click(await screen.findByLabelText(/^Uncertainty/));
    const choice = screen.getByRole("combobox", { name: "Range of" });
    await userEvent.selectOptions(choice, "Service gap");
    expect(maps().fill(MAP, "U1")).toBe(UNCERTAINTY[4]);
    expect(maps().fill(MAP, "U2")).toBe(UNCERTAINTY[0]);
    expect(screen.getByTestId("uncertainty-legend")).toHaveTextContent(
      "Uncertainty of Service gap: how wide the range is (90 % interval, per week)",
    );
    // With the ratio itself on the first map there is nothing to choose.
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Indicator" }),
      "service_gap_ratio",
    );
    expect(screen.queryByRole("combobox", { name: "Range of" })).not.toBeInTheDocument();
    expect(maps().fill(MAP, "U2")).toBe(UNCERTAINTY[4]);
  });

  it("leaves a unit without a ratio (no demand) out of the scale and of the words", async () => {
    show([row("U1", "service_gap_ratio", null), row("U2", "service_gap_ratio", [0.5, 0.2, 0.6])]);
    await userEvent.click(await screen.findByLabelText(/^Uncertainty/));
    expect(maps().fill(MAP, "U1")).toBe(NOT_REPORTED);
    const words = screen.getByTestId("uncertainty-words");
    expect(words).toHaveTextContent("The range is equally wide in every spatial unit (width 0.4).");
    expect(words).not.toHaveTextContent("Unit U1");
  });

  it("does not say that there is no uncertainty when no unit has a ratio", async () => {
    show([row("U1", "service_gap", [10, 0, 50])]);
    await userEvent.click(await screen.findByLabelText(/^Uncertainty/));
    const map = screen.getByTestId("uncertainty-map");
    expect(within(map).getByText(/No spatial unit has a value here/)).toBeVisible();
    expect(map).not.toHaveTextContent("no uncertainty");
  });

  it("keeps the chosen indicator in a run without a gap ratio", async () => {
    const walk = run("r1", [indicator("travel_time_walk_min", "min")]);
    show([row("U1", "travel_time_walk_min", [30, 30, 30], "G1")], walk);
    await userEvent.click(await screen.findByLabelText(/^Uncertainty/));
    expect(screen.queryByRole("combobox", { name: "Range of" })).not.toBeInTheDocument();
    expect(screen.getByTestId("uncertainty-map")).toHaveTextContent(
      "This indicator has no uncertainty: its range has no width.",
    );
  });

  it("reads in Greek", async () => {
    window.localStorage.setItem("sn-lang", "el");
    show(ROWS);
    await userEvent.click(await screen.findByLabelText(/^Αβεβαιότητα/));
    expect(screen.getByTestId("uncertainty-words")).toHaveTextContent(
      "Πιο φαρδύ εύρος: Unit U2, 0,5 (πιθανότατα 0–0,8), πλάτος 0,8. Πιο στενό εύρος: Unit U1",
    );
  });
});
