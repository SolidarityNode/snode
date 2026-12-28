import { cleanup, act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CATALOG, MapRecorder, UNITS, indicator, run } from "../test/results";
import { renderWithSession, stubApi } from "../test/utils";
import { RunPage } from "./RunPage";

const recorder = vi.hoisted(() => ({ current: null as MapRecorder | null }));

vi.mock("../map/MapView", () => ({
  MapView: ({ label, layers }: { label: string; layers: never[] }) => {
    recorder.current?.record(label, layers);
    return <div data-testid="map" aria-label={label} />;
  },
}));

const MAP = "Results map of the selected indicator, per spatial unit of the municipality";
const RUN = run("r1", [indicator("risk", "probability")]);

function result(unit: string, value: number, low: number, high: number) {
  return {
    unit_id: unit,
    unit_name: `Unit ${unit}`,
    group_id: "G1",
    service_id: "S1",
    time_label: "static",
    indicator: "risk",
    mean: value,
    median: value,
    low,
    high,
    baseline: null,
    edge_effect_warning: false,
  };
}

describe("RunPage results map", () => {
  beforeEach(() => {
    recorder.current = new MapRecorder();
    stubApi({
      "GET /runs/r1": () => RUN,
      "GET /runs": () => [RUN],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [result("U1", 0.42, 0.31, 0.55), result("U2", 0.7, 0.2, 0.9)],
      "GET /runs/r1/tables/unit_changes": () => [],
    });
  });

  it("shows intervals, a probability legend, and toggles uncertainty and data quality", async () => {
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(await screen.findByText("0.42 (most likely 0.31–0.55)")).toBeInTheDocument();
    expect(screen.getByTestId("value-legend")).toHaveTextContent(
      "risk: probability, most likely value (fixed scale 0–1)",
    );
    const maps = recorder.current;
    if (!maps) throw new Error("no recorder");
    expect(screen.getByRole("columnheader", { name: "With the scenario" })).toBeVisible();
    expect(screen.getByRole("columnheader", { name: "Spatial unit" })).toBeVisible();
    expect(
      screen.getByText(/Colours show the most likely value; its range \(90 % interval\)/),
    ).toBeVisible();
    expect(
      maps.layers(MAP)[0]?.tooltip?.({
        type: "Feature",
        id: "U1",
        properties: {},
        geometry: { type: "Point", coordinates: [0, 0] },
      }),
    ).toBe("Unit U1: 0.42 (most likely 0.31–0.55)");

    // Defaults: no uncertainty map, no quality layer; the table still marks quality in words.
    expect(screen.queryByTestId("uncertainty-map")).not.toBeInTheDocument();
    expect(maps.layers(MAP).map((l) => l.id)).toEqual(["results"]);
    expect(screen.getByTestId("quality-hidden")).toHaveTextContent(
      "1 of these use estimated or open data",
    );
    const badge = screen.getByText("estimated", { selector: ".badge" });
    expect(badge).toHaveAttribute(
      "title",
      "Data quality of this spatial unit: estimated, not verified by the municipality.",
    );
    expect(screen.getByTestId("value-legend")).not.toHaveTextContent("hatched");

    await userEvent.click(screen.getByLabelText(/Uncertainty/));
    expect(screen.getByTestId("uncertainty-map")).toBeInTheDocument();
    expect(screen.getByTestId("uncertainty-legend")).toHaveTextContent(
      "how wide the range is (90 % interval",
    );
    expect(
      maps
        .layers("Map of how wide the range is, per spatial unit of the municipality")
        .map((l) => l.id),
    ).toEqual(["widths"]);

    await userEvent.click(screen.getByLabelText(/Data quality/));
    expect(maps.layers(MAP).map((l) => l.id)).toEqual(["results", "quality"]);
    expect(screen.queryByTestId("quality-hidden")).not.toBeInTheDocument();
    expect(screen.getByTestId("value-legend")).toHaveTextContent("Quality: estimated (hatched)");
  });

  it("says that a diagnostic run has no explanation and no guide (#90)", async () => {
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(await screen.findByTestId("no-explanation")).toHaveTextContent(
      "This run has no explanation of the service gap and no what-if guide: the diagnostic model does not compute them.",
    );
    expect(screen.queryByTestId("what-if")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("RunPage legend (#252)", () => {
  it("says what the colours mean, which way is better, and what the ends of the scale are", async () => {
    recorder.current = new MapRecorder();
    const walk = { ...indicator("travel_time_walk_min", "min"), better: "lower" };
    const timed = run("r2", [walk]);
    stubApi({
      "GET /runs/r2": () => timed,
      "GET /runs": () => [timed],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r2/results": () => [
        { ...result("U1", 30, 30, 30), indicator: "travel_time_walk_min" },
        {
          ...result("U2", 66, 66, 66),
          indicator: "travel_time_walk_min",
          baseline: 30,
          difference: 36,
          difference_kind: "exact",
          changed: true,
        },
      ],
      "GET /runs/r2/tables/unit_changes": () => [],
      "GET /data-versions/1/layers/network_edges": () => ({
        type: "FeatureCollection",
        features: [],
      }),
      "GET /scenarios/s1/versions/1": () => ({
        body: { closed_edges: { edge_ids: ["E02"], modes: ["walk", "car"] } },
      }),
    });
    renderWithSession(<RunPage />, { path: "/runs/r2", route: "/runs/:runId" });
    const legend = await screen.findByTestId("value-legend");
    expect(legend).toHaveTextContent(
      "Colour shows the walking time to the nearest facility that offers Service 1: blue is a short time, orange a long time. A shorter time is better.",
    );
    expect(within(legend).getByText(/^≤ .*: shorter time \(better\)$/)).toBeInTheDocument();
    expect(within(legend).getByText(/^> .*: longer time \(worse\)$/)).toBeInTheDocument();
    expect(legend).toHaveTextContent("At the municipality's edge (purple outline)");
    // The roads the scenario closes are drawn, and the legend says so.
    expect(legend).toHaveTextContent("Road closed in the scenario (dashed)");
    // In the table the changed value is bold with its map colour, and the note names the road.
    expect(screen.getByTestId("scenario-value")).toHaveTextContent("66 min");
    expect(screen.getByTestId("closed-note")).toHaveTextContent(
      "With the scenario, Unit U2 needs more time to reach the facility: the scenario closes road E02.",
    );
  });
});

describe("RunPage samples size", () => {
  it("warns when the estimated samples file is above the limit", async () => {
    const big = { ...RUN, samples_estimate_bytes: 750_000_000, samples_limit_bytes: 500_000_000 };
    stubApi({
      "GET /runs/r1": () => big,
      "GET /runs": () => [big],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(await screen.findByTestId("samples-warning")).toHaveTextContent(
      "about 750 MB of samples (estimate before compression), above the warning limit of 500 MB",
    );
  });
});

describe("RunPage buffer limit", () => {
  it("warns when a T0 exceeds the time limit of the package's buffer (OQ-28)", async () => {
    const warned = {
      ...RUN,
      buffer_warning: { code: "buffer_limit_exceeded" as const, limit_min: 40, t0_max_min: 45 },
    };
    stubApi({
      "GET /runs/r1": () => warned,
      "GET /runs": () => [warned],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(await screen.findByTestId("buffer-warning")).toHaveTextContent(
      "A T₀ of this run reaches 45 minutes, above the 40 minutes",
    );
  });

  it("says whether the buffer is enough, with 3/4 of its limit (OQ-28 decision 3)", async () => {
    const tested = (sufficient: boolean) => ({
      ...RUN,
      diagnostics: {
        edge_effect_test: {
          sufficient,
          limit_min: 45,
          smaller_limit_min: 33.75,
          services_not_sufficient: sufficient ? [] : ["S1"],
        },
      },
    });
    for (const sufficient of [false, true]) {
      const run = tested(sufficient);
      stubApi({
        "GET /runs/r1": () => run,
        "GET /runs": () => [run],
        "GET /data-versions/1/layers/spatial_units": () => UNITS,
        "GET /data-versions/1/catalog": () => CATALOG,
        "GET /runs/r1/results": () => [],
        "GET /runs/r1/tables/unit_changes": () => [],
      });
      const { unmount } = renderWithSession(<RunPage />, {
        path: "/runs/r1",
        route: "/runs/:runId",
      });
      const note = await screen.findByTestId("edge-effect-test");
      if (sufficient) {
        expect(note).toHaveTextContent("chosen at 33.75 minutes instead of 45");
        expect(note).toHaveTextContent("The buffer is enough.");
      } else {
        expect(note).toHaveClass("banner--warning");
        await waitFor(() => {
          expect(note).toHaveTextContent("more than a tenth of its range for Service 1");
        });
      }
      unmount();
    }
  });

  it("shows nothing when every T0 is within the limit", async () => {
    stubApi({
      "GET /runs/r1": () => RUN,
      "GET /runs": () => [RUN],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    await screen.findByRole("heading", { level: 2 });
    expect(screen.queryByTestId("buffer-warning")).not.toBeInTheDocument();
  });
});

describe("RunPage recorded-only interventions", () => {
  it("lists the population changes it records, and network changes per unit (#79)", async () => {
    const lines = ["spatial unit A1 group G-OLD population +10 persons (recorded only)"];
    const withPlaceholders = { ...RUN, diagnostics: { recorded_only: lines } };
    stubApi({
      "GET /runs/r1": () => withPlaceholders,
      "GET /runs": () => [withPlaceholders],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [
        {
          unit_id: "A1",
          details: [
            "new edge E-NEW N-A1-N-A5 (walk 34 min)",
            "new edge E-NEW is closed by the same scenario: added, then closed, so no net effect (OQ-30)",
          ],
        },
      ],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(
      await screen.findByRole("heading", { name: /Recorded, but not used by the results yet/ }),
    ).toBeVisible();
    const items = screen.getByTestId("recorded-only").querySelectorAll("li");
    expect([...items].map((li) => li.textContent)).toEqual([
      "spatial unit A1 group G-OLD population +10 persons (recorded only)",
    ]);
    expect(screen.getByTestId("unit-changes")).toHaveTextContent(
      "new network edge E-NEW N-A1-N-A5 (walking 34 min)",
    );
    expect(screen.getByTestId("unit-changes")).toHaveTextContent(
      "New network edge E-NEW is closed by the same scenario: added, then closed, so it has no effect (OQ-30).",
    );
  });

  it("translates the recorded lines and changes per unit into Greek", async () => {
    localStorage.setItem("sn-lang", "el");
    const lines = ["spatial unit A1 group G-OLD population +50 persons (recorded only)"];
    const withPlaceholders = { ...RUN, diagnostics: { recorded_only: lines } };
    stubApi({
      "GET /runs/r1": () => withPlaceholders,
      "GET /runs": () => [withPlaceholders],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [
        {
          unit_id: "A2",
          details: ["F3: S-HC staff 4 -> 5", "edge E01 walk: 24 -> 19.2 min", "edge E02 closed"],
        },
      ],
    });
    try {
      renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
      const list = await screen.findByTestId("recorded-only");
      expect([...list.querySelectorAll("li")].map((li) => li.textContent)).toEqual([
        "χωρική μονάδα A1, ομάδα G-OLD: πληθυσμός +50 άτομα (καταγράφεται μόνο)",
      ]);
      expect(screen.getByTestId("unit-changes")).toHaveTextContent(
        "A2 κωδ. A2F3: S-HC: προσωπικό από 4 σε 5τμήμα δικτύου E01, πεζή: 24 → 19.2 λεπτάτο τμήμα δικτύου E02 κλείνει",
      );
    } finally {
      localStorage.removeItem("sn-lang");
    }
  });
});

describe("RunPage details", () => {
  it("says when nothing changed and which modes the hand-check skipped", async () => {
    const checked = {
      ...RUN,
      diagnostics: {
        hand_check: {
          baseline: { available: true, checked: 48, passed: 48 },
          scenario: { available: true, checked: 24, passed: 24, by_mode: { walk: 0, car: 24 } },
        },
      },
    };
    stubApi({
      "GET /runs/r1": () => checked,
      "GET /runs": () => [checked],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [{ unit_id: "U1", details: [] }],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(await screen.findByTestId("no-changes")).toHaveTextContent("No changes");
    expect(screen.getByTestId("hand-check")).toHaveTextContent(
      "With the scenario: 24 of 24 match (car).",
    );
    expect(screen.getByTestId("hand-check-unchecked")).toHaveTextContent(
      "Not checked with the scenario: walking.",
    );
    expect(screen.getByTestId("results-table")).toHaveTextContent("Group 1");
    expect(screen.getByTestId("results-table")).toHaveTextContent("Service 1");
  });

  it("says once that nothing was checked when no mode has hand-checked times (#79)", async () => {
    const none = {
      ...RUN,
      diagnostics: {
        hand_check: {
          baseline: { available: true, checked: 48, passed: 48 },
          scenario: { available: false, checked: 0, passed: 0, by_mode: { walk: 0, car: 0 } },
        },
      },
    };
    stubApi({
      "GET /runs/r1": () => none,
      "GET /runs": () => [none],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(await screen.findByTestId("hand-check")).toHaveTextContent(
      "No hand-check times exist for this scenario's network.",
    );
    expect(screen.queryByTestId("hand-check-unchecked")).toBeNull();
  });

  it("shows a translated page with a way back when the run does not exist", async () => {
    localStorage.setItem("sn-lang", "el");
    stubApi({
      "GET /runs/missing": () =>
        new Response(JSON.stringify({ detail: "run not found" }), { status: 404 }),
    });
    try {
      renderWithSession(<RunPage />, { path: "/runs/missing", route: "/runs/:runId" });
      expect(await screen.findByTestId("run-not-found")).toHaveTextContent(
        "Η εκτέλεση δεν βρέθηκε",
      );
      expect(screen.getByRole("link", { name: "Πίσω στα Σενάρια" })).toHaveAttribute(
        "href",
        "/scenarios",
      );
      expect(screen.queryByText("run not found")).toBeNull();
    } finally {
      localStorage.removeItem("sn-lang");
    }
  });
});

describe("RunPage provenance warnings", () => {
  it("warns about dirty code and refused reuse, and marks a drawn seed", async () => {
    const run = {
      ...RUN,
      code_version: "0123456789ab-dirty",
      code_version_dirty: true,
      reuse_refused: "run x: samples file of run x is missing",
      seed: 424242,
      seed_source: "drawn",
      environment: { python: "3.12.16", numpy: "2.3.0", platform: "Linux" },
    };
    stubApi({
      "GET /runs/r1": () => run,
      "GET /runs": () => [run],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(await screen.findByTestId("dirty-code")).toHaveTextContent(
      "uncommitted changes or of unknown version (0123456789ab-dirty)",
    );
    expect(screen.getByTestId("reuse-refused")).toHaveTextContent("failed the integrity check");
    expect(screen.getByText("424242 (drawn, none was given)")).toBeInTheDocument();
    expect(screen.getByText("python 3.12.16 · numpy 2.3.0 · platform Linux")).toBeInTheDocument();
  });
});

describe("RunPage reuse for another scenario version (#118)", () => {
  const open = (state?: object) => {
    stubApi({
      "GET /runs/r1": () => RUN,
      "GET /runs": () => [RUN],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [],
    });
    renderWithSession(<RunPage />, {
      path: { pathname: "/runs/r1", state },
      route: "/runs/:runId",
    });
  };

  it("says for which version the run was computed and which one was asked for", async () => {
    open({ reusedForVersion: 3 });
    expect(await screen.findByTestId("reused-note")).toHaveTextContent(
      "Same content as version 1; reused. Version 3 of the scenario was not computed again.",
    );
  });

  it("says nothing when the run is opened without starting it", async () => {
    open();
    expect(await screen.findByTestId("run-model")).toBeInTheDocument();
    expect(screen.queryByTestId("reused-note")).not.toBeInTheDocument();
  });
});

describe("RunPage readable results (#162)", () => {
  it("names the ΤΚ with its code, shows differences in words and a summary sentence", async () => {
    localStorage.setItem("sn-lang", "el");
    const walk = {
      ...indicator("travel_time_walk_min", "min"),
      deterministic: true,
      better: "lower",
    };
    const readable = run("r1", [walk], { unit_type: "postal_code" });
    const row = (unit: string, value: number, before: number) => ({
      ...result(unit, value, value, value),
      indicator: "travel_time_walk_min",
      baseline: before,
      baseline_low: before,
      baseline_high: before,
      difference: value - before,
      difference_kind: "exact",
      changed: value !== before,
    });
    stubApi({
      "GET /runs/r1": () => readable,
      "GET /runs": () => [readable],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/layers/facilities": () => ({
        type: "FeatureCollection",
        features: [
          { type: "Feature", id: "F3", properties: { name: "Care office 3" }, geometry: null },
        ],
      }),
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [row("U1", 66, 30), row("U2", 18, 18)],
      "GET /runs/r1/summary": () => ({
        indicator: "travel_time_walk_min",
        group_id: "G1",
        service_id: "S1",
        units: 2,
        changed: [
          {
            unit_id: "U1",
            unit_name: "Unit U1",
            before: 30,
            before_low: 30,
            before_high: 30,
            after: 66,
            after_low: 66,
            after_high: 66,
            difference: 36,
            difference_kind: "exact",
          },
        ],
        unchanged: 1,
        without_baseline: 0,
      }),
      "GET /runs/r1/tables/unit_changes": () => [
        { unit_id: "U1", details: ["F3: S1 staff 4 -> 5", "edge E02 closed"] },
      ],
    });
    try {
      renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
      expect(await screen.findByTestId("results-summary")).toHaveTextContent(
        "Με το σενάριο, ο δείκτης «Χρόνος πεζή έως την πλησιέστερη δομή (διαγνωστικό)» αλλάζει σε 1 από τις 2 ΤΚ: Unit U1: ο πεζός χρειάζεται 36 λεπτά περισσότερα για να φτάσει στην πλησιέστερη δομή που προσφέρει «Service 1» (από 30 λεπτά σε 66 λεπτά). Στις άλλες 1 δεν αλλάζει τίποτα.",
      );
      expect(screen.getByRole("columnheader", { name: "ΤΚ" })).toBeVisible();
      expect(screen.getByRole("columnheader", { name: "Διαφορά" })).toBeVisible();
      expect(screen.getByTestId("exact-note")).toHaveTextContent("χωρίς αβεβαιότητα");
      const table = screen.getByTestId("results-table");
      expect(table).toHaveTextContent("Unit U1 κωδ. U1");
      expect(table).toHaveTextContent("66 λεπτά");
      expect(screen.getByTestId("changed")).toHaveTextContent("+36 λεπτά (χειρότερα)");
      expect(screen.getByTestId("phrase")).toHaveTextContent(
        "ο πεζός χρειάζεται 36 λεπτά περισσότερα για να φτάσει στην πλησιέστερη δομή που προσφέρει «Service 1»",
      );
      expect(table).toHaveTextContent("καμία αλλαγή");
      expect(table).not.toHaveTextContent("ντετερμινιστικό");
      expect(screen.getByTestId("unit-changes")).toHaveTextContent(
        "Care office 3: Service 1: προσωπικό από 4 σε 5",
      );
    } finally {
      localStorage.removeItem("sn-lang");
    }
  });
});

describe("RunPage Paper 1 results (#73)", () => {
  const PAPER1 = run(
    "r1",
    ["estimated_demand", "supply", "service_gap", "service_gap_car", "service_gap_no_car"].map(
      (id) => indicator(id, "service units per week"),
    ),
    {
      model_id: "paper1-service-gap",
      model_version: "0.3.0",
      diagnostic: false,
      is_baseline: true,
      all_residents: true,
      diagnostics: {
        not_computed: [
          { unit_id: "U1", group_id: "G1", service_id: "S1", parameter: "car_access_share" },
          { unit_id: "U2", group_id: "G1", service_id: "S1", parameter: "car_access_share" },
        ],
        car_time_defaults: [
          { parameter: "parking_min", zone_type: "urban" },
          { parameter: "parking_min", zone_type: "rural" },
          { parameter: "traffic_factor", zone_type: null },
        ],
        public_transport: "no public transport data",
      },
    },
  );
  const units = {
    type: "FeatureCollection",
    features: ["U1", "U2"].map((id) => ({
      type: "Feature",
      id,
      properties: { role: "core", municipality_id: "M-B" },
      geometry: null,
    })),
  };
  function value(unit: string, id: string, median: number) {
    return {
      ...result(unit, median, median - 1, median + 1),
      group_id: "ALL",
      indicator: id,
    };
  }

  beforeEach(() => {
    recorder.current = new MapRecorder();
    stubApi({
      "GET /runs/r1": () => PAPER1,
      "GET /runs": () => [PAPER1],
      "GET /data-versions/1/layers/spatial_units": () => units,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [
        value("U1", "service_gap", 9),
        value("U2", "service_gap", 2),
        value("U1", "estimated_demand", 20),
        value("U1", "supply", 11),
        value("U1", "service_gap_car", 1),
        value("U1", "service_gap_no_car", 8),
      ],
      "GET /runs/r1/tables/.*": () => [],
    });
  });

  it("starts with all residents, says groups do not add up, and names the model", async () => {
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    const group = await screen.findByRole("combobox", { name: "Group" });
    expect(group).toHaveValue("ALL");
    expect(
      screen.getByText(/The results of the groups do not add up to those of all residents/),
    ).toBeVisible();
    expect(screen.getByTestId("run-model")).toHaveTextContent("Model: paper1-service-gap 0.3.0");
  });

  it("says which traffic and parking values were missing (OQ-53, #204)", async () => {
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(await screen.findByTestId("car-time-defaults")).toHaveTextContent(
      "No value for time to park the car (urban, rural); traffic factor on car travel times " +
        "(whole study area): car times leave it out (traffic factor 1, parking 0 minutes).",
    );
  });

  it("says that public transport is not counted, only on runs that record it (#77)", async () => {
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    expect(await screen.findByTestId("no-public-transport")).toHaveTextContent(
      "This run does not count public transport: residents without a car walk to the facilities.",
    );
    cleanup();
    stubApi({ "GET /runs/r1": () => ({ ...PAPER1, status: "queued", diagnostics: {} }) });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    await screen.findByTestId("run-model");
    expect(screen.queryByTestId("no-public-transport")).not.toBeInTheDocument();
  });

  it("keeps a group the run could not compute in the list, disabled, with the reason", async () => {
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    const group = await screen.findByRole("combobox", { name: "Group" });
    const option = within(group).getByRole("option", { name: /Group 1/ });
    expect(option).toBeDisabled();
    expect(option).toHaveTextContent(
      "Group 1 (not computed: no car-access share for this group in M-B)",
    );
  });

  it("shows a unit's values with the split by car access", async () => {
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    const details = await screen.findByTestId("unit-details");
    await userEvent.selectOptions(within(details).getByRole("combobox"), "U1");
    const table = within(details).getByTestId("unit-details-table");
    expect(
      within(table).getByRole("row", { name: /Service gap, residents without a car/ }),
    ).toHaveTextContent("8 per week (most likely 7–9)");
    expect(
      within(table).getByRole("row", { name: /Service gap, residents with a car/ }),
    ).toHaveTextContent("1 per week (most likely 0–2)");
    expect(table).toHaveTextContent("Estimated demand");
    expect(
      within(details).getByText(/sum of the gaps of residents with a car and without/),
    ).toBeVisible();
  });

  it("has the unit's explanation in its details and the area's guide apart (#90)", async () => {
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    const details = await screen.findByTestId("unit-details");
    // This run was made before the tables existed: both say so, without an error.
    expect(await screen.findByText(/This run has no what-if guide/)).toBeVisible();
    expect(details).not.toContainElement(screen.getByTestId("what-if"));
    await userEvent.selectOptions(within(details).getByRole("combobox"), "U1");
    expect(
      await within(details).findByText(/This run has no explanation of the service gap/),
    ).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByTestId("no-explanation")).toBeNull();
  });
});

describe("RunPage without the scenario, Paper 1 model (#356)", () => {
  const gap = { ...indicator("service_gap", "service units per week"), better: "lower" };
  const scenario = run("r1", [gap], { model_id: "paper1-service-gap", diagnostic: false });
  const row = (unit: string, value: number, before: number | null) => ({
    ...result(unit, value, value - 1, value + 1),
    indicator: "service_gap",
    baseline: before,
    baseline_low: before === null ? null : before - 2,
    baseline_high: before === null ? null : before + 2,
    difference: before === null ? null : value - before,
    difference_kind: before === null ? null : "medians",
    changed: before !== null && value !== before,
  });
  const show = (rows: ReturnType<typeof row>[], summary: object) => {
    stubApi({
      "GET /runs/r1": () => scenario,
      "GET /runs": () => [scenario],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => rows,
      "GET /runs/r1/summary": () => ({
        indicator: "service_gap",
        group_id: "G1",
        service_id: "S1",
        units: 2,
        ...summary,
      }),
      "GET /runs/r1/tables/unit_changes": () => [],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
  };
  const change = {
    unit_id: "U1",
    unit_name: "Unit U1",
    before: 5,
    before_low: 3,
    before_high: 7,
    after: 12,
    after_low: 11,
    after_high: 13,
    difference: 7,
    difference_kind: "medians",
  };

  it("shows both values with their ranges, in the table and in the sentence", async () => {
    show([row("U1", 12, 5), row("U2", 4, 4)], {
      changed: [change],
      unchanged: 1,
      without_baseline: 0,
    });
    const summary = await screen.findByTestId("results-summary");
    expect(summary).toHaveTextContent("changes in 1 of the 2");
    expect(summary).toHaveTextContent(
      "(from 5 per week (most likely 3–7) to 12 per week (most likely 11–13))",
    );
    const line = within(screen.getByTestId("results-table")).getByRole("row", { name: /U1/ });
    const cells = within(line).getAllByRole("cell");
    expect(cells[0]).toHaveTextContent("12 per week (most likely 11–13)");
    expect(cells[1]).toHaveTextContent("5 per week (most likely 3–7)");
    expect(cells[2]).toHaveTextContent("+7 per week (worse)");
    // A run made before runs stored their own effect says so (#43).
    expect(screen.getByTestId("difference-note")).toHaveTextContent(
      "The difference is between the two most likely values, from a run of the current situation, and has no range.",
    );
  });

  it("shows the difference taken draw by draw with its range (#43)", async () => {
    const drawn = (unit: string, extra: object) => ({
      ...row(unit, 9.88, 2.48),
      difference_kind: "draws",
      changed: true,
      ...extra,
    });
    const rows = [
      drawn("U1", {
        difference: 6.52,
        difference_low: 0.54,
        difference_high: 11.07,
        changed_share: 1,
      }),
      // A most likely difference of 0 that is not 0 in some draws is a change.
      drawn("U2", { difference: 0, difference_low: 0, difference_high: 0, changed_share: 0.03 }),
    ];
    show(rows, {
      changed: [
        {
          ...change,
          difference: 6.52,
          difference_low: 0.54,
          difference_high: 11.07,
          difference_kind: "draws",
          changed_share: 1,
        },
      ],
      unchanged: 0,
      without_baseline: 0,
    });
    const text = "+6.52 per week (most likely between +0.54 and +11.07) (worse)";
    expect(await screen.findByTestId("results-summary")).toHaveTextContent(`Unit U1: ${text}`);
    const table = within(screen.getByTestId("results-table"));
    const cell = (unit: RegExp) =>
      within(table.getByRole("row", { name: unit })).getAllByRole("cell")[2];
    expect(cell(/U1/)).toHaveTextContent(text);
    expect(cell(/U2/)).toHaveTextContent(
      /^0 per week \(most likely between 0 and 0\), changes in 3 % of the draws$/,
    );
    expect(screen.getByTestId("difference-note")).toHaveTextContent("taken draw by draw");
    await userEvent.click(table.getByRole("row", { name: /U1/ }));
    expect(screen.getByTestId("selected-difference")).toHaveTextContent(`Difference: ${text}`);
  });

  it("shows no change with its range where no draw changes (#43)", async () => {
    const none = {
      difference: 0,
      difference_low: 0,
      difference_high: 0,
      difference_kind: "draws",
      changed_share: 0,
      changed: false,
    };
    show([{ ...row("U1", 5, 5), ...none }], {
      changed: [],
      unchanged: 1,
      without_baseline: 0,
    });
    const table = await screen.findByTestId("results-table");
    expect(table).toHaveTextContent("no change (most likely 0–0)");
    expect(screen.queryByTestId("scenario-value")).toBeNull();
  });

  it("shows — without a baseline run and does not say that nothing changes", async () => {
    show([row("U1", 12, null), row("U2", 4, null)], {
      changed: [],
      unchanged: 0,
      without_baseline: 2,
    });
    expect(await screen.findByTestId("results-summary")).toHaveTextContent(
      /^“Service gap” has no value without the scenario to compare with\.$/,
    );
    const line = within(screen.getByTestId("results-table")).getByRole("row", { name: /U1/ });
    const cells = within(line).getAllByRole("cell");
    expect(cells[1]).toHaveTextContent(/^—$/);
    expect(cells[2]).toHaveTextContent(/^—$/);
  });

  it("counts apart the units without a value when none of the others changes", async () => {
    show([row("U1", 4, 4), row("U2", 4, null)], {
      changed: [],
      unchanged: 1,
      without_baseline: 1,
    });
    expect(await screen.findByTestId("results-summary")).toHaveTextContent(
      "does not change in any of the 1 spatial units. 1 have no value without the scenario.",
    );
  });
});

describe("RunPage scenario in the Paper 1 model (#78)", () => {
  it("lists the changes applied and links to the travel times of the companion run", async () => {
    const paper1 = {
      ...RUN,
      travel_times_run_id: "r2",
      diagnostics: {
        scenario_changes: ["F1: S-HC staff 4 -> 5", "F1: S-HC staff_hours 130 -> 162.5"],
      },
    };
    stubApi({
      "GET /runs/r1": () => paper1,
      "GET /runs": () => [paper1],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [],
      "GET /runs/r1/tables/unit_changes": () => [],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    const applied = await screen.findByTestId("applied-changes");
    expect(applied.querySelectorAll("li")).toHaveLength(2);
    const section = screen.getByTestId("travel-times");
    expect(section).toHaveTextContent("Travel times (without traffic and parking)");
    expect(within(section).getByRole("link", { name: "Open the travel times" })).toHaveAttribute(
      "href",
      "/runs/r2",
    );
  });
});

describe("RunPage form of the access weight (#81)", () => {
  function show(form: "gaussian" | "cutoff") {
    recorder.current = new MapRecorder();
    const paper1 = (id: string, w_form: string) =>
      run(id, [indicator("risk", "probability")], {
        model_id: "paper1-service-gap",
        diagnostic: false,
        is_baseline: true,
        config: { n_samples: 500, w_form },
        w_form,
      });
    const { calls } = stubApi({
      "GET /runs/r1": () => paper1("r1", form),
      "GET /runs": () => [paper1("r1", form), paper1("r2", "cutoff")],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /runs/r1/results": () => [result("U1", 0.42, 0.31, 0.55)],
      "GET /runs/r1/tables/unit_changes": () => [],
      "POST /runs": () => paper1("r2", "cutoff"),
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    return calls;
  }

  it("starts the same run with the plain cut-off from a Gaussian run", async () => {
    const calls = show("gaussian");
    const button = await screen.findByRole("button", { name: "Run with the plain cut-off" });
    expect(screen.queryByTestId("weight-form")).not.toBeInTheDocument();
    expect(screen.getByText("Form of the access weight")).toBeVisible();
    expect(screen.getByText(/^gradual decrease up to the time limit/)).toBeVisible();
    // Another run of the scenario says when it uses the plain cut-off.
    expect(screen.getByTestId("sibling-runs")).toHaveTextContent("plain cut-off");
    await userEvent.click(button);
    await waitFor(() => {
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        scenario_id: "s1",
        scenario_version: 1,
        data_version_id: 1,
        seed: 1,
        force: false,
        config: { w_form: "cutoff", n_samples: 500 },
      });
    });
  });

  it("marks a run with the plain cut-off as a comparison", async () => {
    show("cutoff");
    expect(await screen.findByTestId("weight-form")).toHaveTextContent(
      "This run uses the plain cut-off",
    );
    await screen.findByTestId("results-table");
    expect(
      screen.queryByRole("button", { name: "Run with the plain cut-off" }),
    ).not.toBeInTheDocument();
  });
});

describe("RunPage selected spatial unit (#267)", () => {
  const IDS = ["estimated_demand", "supply", "service_gap", "service_gap_no_car"];
  const paper1 = run(
    "r1",
    IDS.map((id) => indicator(id, "service units per week")),
    { model_id: "paper1-service-gap", diagnostic: false, is_baseline: true },
  );
  const cell = (unit: string, id: string, value: number) => ({
    ...result(unit, value, value - 0.1, value + 3),
    indicator: id,
  });
  const scrolled = vi.fn();

  beforeEach(async () => {
    recorder.current = new MapRecorder();
    scrolled.mockClear();
    vi.spyOn(Element.prototype, "scrollIntoView").mockImplementation(function (this: Element) {
      scrolled(this.getAttribute("data-unit"));
    });
    stubApi({
      "GET /runs/r1": () => paper1,
      "GET /runs": () => [paper1],
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/catalog": () => ({
        ...CATALOG,
        services: [{ service_id: "S1", name: "Desk", service_unit: "appointment" }],
      }),
      "GET /runs/r1/results": () => [
        cell("U1", "service_gap", 4.44),
        cell("U2", "service_gap", 0.3),
        cell("U1", "estimated_demand", 20.4),
        cell("U1", "supply", 1.2),
        cell("U1", "service_gap_no_car", 0),
        cell("U1", "accessibility_walk", 0.5),
      ],
      "GET /runs/r1/tables/unit_changes": () => [],
    });
    renderWithSession(<RunPage />, { path: "/runs/r1", route: "/runs/:runId" });
    await screen.findByTestId("results-table");
  });

  const row = (unit: string) =>
    within(screen.getByTestId("results-table")).getByRole("row", { name: new RegExp(unit) });
  const outlined = () =>
    recorder.current
      ?.layers(MAP)
      .find((l) => l.id === "route-unit")
      ?.data.features.map((f) => f.id);

  it("selects the table row of a unit clicked on the map and scrolls to it", async () => {
    expect(screen.getByTestId("selected-unit")).toHaveTextContent("Click a spatial unit");
    act(() => {
      recorder.current?.layers(MAP)[0]?.onSelect?.({
        type: "Feature",
        id: "U1",
        properties: {},
        geometry: { type: "Point", coordinates: [0, 0] },
      });
    });
    await waitFor(() => {
      expect(row("U1")).toHaveAttribute("aria-selected", "true");
    });
    expect(row("U2")).toHaveAttribute("aria-selected", "false");
    expect(scrolled.mock.calls).toEqual([["U1"]]);
    const box = screen.getByTestId("selected-unit");
    expect(box).toHaveTextContent("4.44 appointments per week (most likely 4.34–7.44)");
    expect(box).toHaveTextContent("about 4 appointments for “Desk”");
    expect(screen.getByTestId("value-legend")).toHaveTextContent("Selected spatial unit");
  });

  it("outlines on the map the unit of a clicked row, without scrolling", async () => {
    expect(outlined()).toBeUndefined();
    await userEvent.click(row("U2"));
    expect(outlined()).toEqual(["U2"]);
    expect(screen.getByTestId("selected-unit")).toHaveTextContent("Unit U2");
    expect(scrolled).not.toHaveBeenCalled();
  });

  it("works with the keyboard alone: arrows or Tab between rows, Enter or Space to select", async () => {
    row("U1").focus();
    await userEvent.keyboard("{ArrowDown}");
    expect(row("U2")).toHaveFocus();
    expect(outlined()).toBeUndefined();
    await userEvent.keyboard("{Enter}");
    expect(outlined()).toEqual(["U2"]);
    await userEvent.keyboard("{ArrowUp}");
    await userEvent.keyboard(" ");
    expect(outlined()).toEqual(["U1"]);
    await userEvent.tab();
    expect(row("U2")).toHaveFocus();
  });

  it("says each value in words in the notes, with rounded numbers", async () => {
    const who = "the residents of Unit U1 in the group “Group 1”";
    const note = "These are appointments for the whole spatial unit, not per person.";
    expect(row("U1")).toHaveTextContent(
      `In a typical week, about 4 appointments for “Desk” that ${who} would ask for are not covered by the facilities they can reach.`,
    );
    expect(row("U1")).toHaveTextContent(`${note} One appointment is one visit to the facility.`);
    expect(row("U2")).toHaveTextContent("less than 1 appointment for “Desk”");
    const choose = (id: string) =>
      userEvent.selectOptions(screen.getByRole("combobox", { name: "Indicator" }), id);
    await choose("estimated_demand");
    expect(row("U1")).toHaveTextContent(
      `${who} would ask for about 20 appointments for “Desk” (an estimate).`,
    );
    await choose("supply");
    expect(row("U1")).toHaveTextContent(
      `about 1 appointment for “Desk” for ${who} can be covered by the facilities they can reach.`,
    );
    await choose("service_gap_no_car");
    expect(row("U1")).toHaveTextContent(
      `most likely no demand of ${who} without a car for “Desk” is left unmet.`,
    );
    expect(row("U1")).not.toHaveTextContent(note);
  });
});
