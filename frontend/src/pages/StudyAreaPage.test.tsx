import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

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
    properties: { stop_id: id, name: `Stop ${id}`, node_id: "N", walk_min: 1 },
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

function stub(lines: unknown[], zones: unknown = EMPTY) {
  return stubApi({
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
