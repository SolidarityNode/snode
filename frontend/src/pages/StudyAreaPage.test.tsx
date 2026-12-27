import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { indicator, run } from "../test/results";
import { renderWithSession, stubApi } from "../test/utils";
import { StudyAreaPage } from "./StudyAreaPage";

vi.mock("../map/MapView", () => ({ MapView: () => <div data-testid="map" /> }));

const DV = {
  id: 1,
  package_id: "demo",
  version: "1.0.0",
  schema_version: "2.1",
  created: "2026-12-01",
  active: true,
  imported_at: "2026-12-01T00:00:00Z",
  synthetic: true,
  study_area: { core_municipalities: ["M-A"] },
  changelog: [],
  coverage: [],
  edge_effect_units: [],
  processing_notes: [],
};
const EMPTY = { type: "FeatureCollection", features: [] };
const FACILITIES = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      id: "F2",
      properties: {
        facility_id: "F2",
        name: "Service desk 2",
        operating_hours: "Mo-Fr 08:00-16:00",
        operating_hours_pattern: JSON.stringify({
          mo: [["08:00", "16:00"]],
          tu: [["08:00", "16:00"]],
          we: [["08:00", "16:00"]],
          th: [["08:00", "16:00"]],
          fr: [["08:00", "16:00"]],
          sa: [],
          su: [],
        }),
      },
      geometry: { type: "Point", coordinates: [20, 35] },
    },
  ],
};
const STOPS = {
  type: "FeatureCollection",
  features: ["ST-A4", "ST-F2"].map((id, i) => ({
    type: "Feature",
    id,
    properties: { stop_id: id, name: `Stop ${id}` },
    geometry: { type: "Point", coordinates: [20 + i / 100, 35] },
  })),
};
const LINES = [
  {
    route_id: "L2",
    short_name: "2",
    long_name: "A4 – Service desk 2",
    days: ["mo", "we", "fr"],
    trips_per_week: 12,
    stops: [
      { stop_id: "ST-A4", name: "A4 crossroads" },
      { stop_id: "ST-F2", name: "Service desk 2" },
    ],
  },
];

const ZONES = {
  type: "FeatureCollection",
  features: [
    ["Z-A-URBAN", "urban"],
    ["Z-A-PERI", "peri_urban"],
    ["Z-B-RURAL", "rural"],
  ].map(([id, zone], i) => ({
    type: "Feature",
    id,
    properties: { zone_id: id, zone_type: zone, municipality_id: "M-A" },
    geometry: {
      type: "Polygon",
      coordinates: [
        [
          [20 + i, 35],
          [21 + i, 35],
          [21 + i, 36],
          [20 + i, 35],
        ],
      ],
    },
  })),
};

const CATALOG = {
  groups: [],
  services: [
    { service_id: "S-HC", name: "Home care", service_unit: "hour" },
    { service_id: "S-SD", name: "Social services desk", service_unit: "appointment" },
  ],
};

function stub(lines: unknown[], zones: unknown = EMPTY, more: Parameters<typeof stubApi>[0] = {}) {
  return stubApi({
    ...more,
    "GET /data-versions/1/catalog": () => CATALOG,
    "GET /data-versions/1/layers/zones": () => zones,
    "GET /data-versions/active": () => DV,
    "GET /data-versions/1/layers/municipalities": () => EMPTY,
    "GET /data-versions/1/layers/spatial_units": () => EMPTY,
    "GET /data-versions/1/layers/network_edges": () => EMPTY,
    "GET /data-versions/1/layers/network_nodes": () => EMPTY,
    "GET /data-versions/1/layers/facilities": () => FACILITIES,
    "GET /data-versions/1/layers/transit_stops": () => STOPS,
    "GET /data-versions/1/transit": () => lines,
  });
}

describe("study area: public transport and opening hours (#64)", () => {
  it("lists every line with its stops and the days it runs", async () => {
    stub(LINES);
    renderWithSession(<StudyAreaPage />, { session: { activeDataVersion: DV } as never });
    const list = await screen.findByTestId("transit-lines");
    expect(within(list).getByText("Line 2: A4 – Service desk 2")).toBeInTheDocument();
    expect(list).toHaveTextContent("Runs: Mon, Wed, Fri. 12 trips a week.");
    expect(list).toHaveTextContent("Stops: A4 crossroads – Service desk 2");
  });

  it("says when the package has no timetable", async () => {
    stub([]);
    renderWithSession(<StudyAreaPage />, { session: { activeDataVersion: DV } as never });
    expect(await screen.findByText(/no public transport timetable/)).toBeInTheDocument();
  });

  it("shows a facility's opening hours per day of the week, closed days included", async () => {
    stub(LINES);
    renderWithSession(<StudyAreaPage />, { session: { activeDataVersion: DV } as never });
    await userEvent.click(await screen.findByRole("button", { name: /F2 · Service desk 2/ }));
    const table = await screen.findByTestId("opening-days");
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(8); // header and seven days
    expect(rows[1]).toHaveTextContent("Mon08:00–16:00");
    expect(rows[6]).toHaveTextContent("Satclosed");
    await waitFor(() => {
      expect(screen.queryByText("operating_hours_pattern")).not.toBeInTheDocument();
    });
  });
});

describe("study area: zones for traffic and parking (#208)", () => {
  it("names the three zone types in the legend and a zone's type in its details", async () => {
    stub(LINES, ZONES);
    renderWithSession(<StudyAreaPage />, { session: { activeDataVersion: DV } as never });
    for (const zone of ["urban", "peri-urban", "rural"]) {
      expect(await screen.findByText(`Zone for traffic and parking: ${zone}`)).toBeInTheDocument();
    }
    await userEvent.click(await screen.findByRole("button", { name: /Z-A-PERI/ }));
    const details = await screen.findByTestId("feature-attributes");
    expect(details).toHaveTextContent("Zone for traffic and parking Z-A-PERI");
    expect(details).toHaveTextContent("Zone type (traffic and parking)peri-urban");
  });

  it("shows no zone types when the package has no zone layer", async () => {
    stub(LINES);
    renderWithSession(<StudyAreaPage />, { session: { activeDataVersion: DV } as never });
    await screen.findByTestId("transit-lines");
    expect(screen.queryByText(/Zone for traffic and parking:/)).not.toBeInTheDocument();
  });
});

describe("study area: what limits a facility's capacity (#77)", () => {
  const paper1 = (id: string, extra: Record<string, unknown> = {}) =>
    run(id, [indicator("service_gap", "service units per week")], {
      model_id: "paper1-service-gap",
      is_baseline: true,
      w_form: "gaussian",
      diagnostics: {
        throughput_warnings: [
          { facility_id: "F2", service_id: "S-SD", throughput_week: 100, share_of_draws: 0.842 },
          { facility_id: "F1", service_id: "S-HC", throughput_week: 90, share_of_draws: 0.3 },
        ],
      },
      ...extra,
    });
  const row = (service: string, extra: Record<string, unknown> = {}) => ({
    facility_id: "F2",
    service_id: service,
    source: "bottleneck_rule",
    level: "facility_data",
    bottleneck: "staff_hours",
    bottleneck_share: 1,
    ...extra,
  });
  async function openF2(runs: unknown[], rows: unknown[]) {
    const api = stub(LINES, EMPTY, {
      "GET /runs": () => runs,
      "GET /runs/newest/tables/capacity": () => rows,
    });
    renderWithSession(<StudyAreaPage />, { session: { activeDataVersion: DV } as never });
    await userEvent.click(await screen.findByRole("button", { name: /F2 · Service desk 2/ }));
    const panel = await screen.findByTestId("facility-capacity");
    return { panel, api };
  }

  it("names the bottleneck, its source level and the throughput warning per service", async () => {
    const { panel } = await openF2(
      [
        // Not the current situation as other results mean it: another model, the plain cut-off,
        // or not finished.
        run("diagnostic", [], { is_baseline: true }),
        paper1("cutoff", { w_form: "cutoff" }),
        paper1("queued", { status: "queued" }),
        paper1("newest"),
        paper1("older"),
      ],
      [
        row("S-HC"),
        row("S-SD", { level: "regulatory", bottleneck_share: 0.653 }),
        row("S-SD", { facility_id: "F1", bottleneck: "opening_hours" }),
      ],
    );
    const care = within(panel).getByTestId("capacity-S-HC");
    expect(care).toHaveTextContent("Home care");
    expect(care).toHaveTextContent("Limited by staff hours. Least reliable source");
    expect(care).toHaveTextContent("facility data");
    expect(within(care).queryByTestId("throughput-warning")).not.toBeInTheDocument();
    const desk = within(panel).getByTestId("capacity-S-SD");
    expect(desk).toHaveTextContent("Limited by staff hours in 65 % of the draws.");
    expect(desk).toHaveTextContent("regulatory data");
    expect(within(desk).getByTestId("throughput-warning")).toHaveTextContent(
      "the facility delivers 100 appointments per week, more than its capacity in 84 % of the draws",
    );
    expect(panel).not.toHaveTextContent("opening hours");
    expect(within(panel).getByRole("link", { name: "Open the run" })).toHaveAttribute(
      "href",
      "/runs/newest",
    );
  });

  it("says when the declared maximum applies", async () => {
    const { panel } = await openF2(
      [paper1("newest")],
      [row("S-HC", { source: "declared_maximum", level: "declared", bottleneck: null })],
    );
    expect(panel).toHaveTextContent(
      "The declared maximum applies. Its source: declared by the municipality.",
    );
    expect(panel).not.toHaveTextContent("Limited by");
  });

  it("says that it is not known without a finished run of the current situation", async () => {
    const { panel } = await openF2([paper1("queued", { status: "running" })], []);
    expect(panel).toHaveTextContent("Not known: there is no finished run");
  });
});
