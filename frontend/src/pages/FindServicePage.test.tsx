import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithSession, stubApi } from "../test/utils";
import { FindServicePage } from "./FindServicePage";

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
  study_area: {},
  changelog: [],
  coverage: [],
  edge_effect_units: [],
};
const UNITS = {
  type: "FeatureCollection",
  features: [
    { type: "Feature", id: "A3", properties: { name: "Unit A3", role: "core" }, geometry: null },
    { type: "Feature", id: "B1", properties: { name: "Unit B1", role: "buffer" }, geometry: null },
  ],
};
const FACILITIES = { type: "FeatureCollection", features: [] };
const CATALOG = {
  groups: [{ group_id: "G1", name: "Group 1" }],
  services: [{ service_id: "S-HC", name: "Home care" }],
};

function facility(id: string, name: string, minutes: number | null, open: boolean | null) {
  return {
    facility_id: id,
    name,
    facility_type: "office",
    travel_time_min: minutes,
    open,
    opening_hours: open === null ? null : "Mo-Fr 08:00-16:00",
    suggested: false,
  };
}

describe("find a service", () => {
  it("asks for the unit, the service, the mode and the time only, and shows the suggestion", async () => {
    const { fetchMock } = stubApi({
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/layers/facilities": () => FACILITIES,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /find-service": () => ({
        package_id: "demo",
        package_version: "1.0.0",
        service: "S-HC",
        unit: "A3",
        mode: "walk",
        day: "mo",
        time: "10:00",
        facilities: [
          { ...facility("F1", "Centre 1", 30, true), suggested: true },
          facility("F3", "Office 3", 54, false),
          facility("F9", "Far office", null, null),
        ],
      }),
    });
    const queries = (): string[] =>
      fetchMock.mock.calls
        .map(([input]) => (input instanceof Request ? input.url : String(input)))
        .filter((u) => u.includes("/find-service"));
    renderWithSession(<FindServicePage />, { session: { activeDataVersion: DV as never } });
    expect(await screen.findByTestId("find-summary")).toHaveTextContent(
      "Suggested: Centre 1, 30 min (walking).",
    );
    const table = screen.getByTestId("find-list");
    expect(within(table).getByRole("row", { name: /Centre 1/ })).toHaveTextContent("Suggested");
    expect(within(table).getByRole("row", { name: /Office 3/ })).toHaveTextContent("closed");
    expect(within(table).getByRole("row", { name: /Far office/ })).toHaveTextContent(
      "cannot be reached on the network",
    );
    // The map has a legend for its markers (#252).
    expect(screen.getByText("Suggested facility (nearest that is not closed)")).toBeInTheDocument();
    expect(screen.getByText("Closed at this time (dashed)")).toBeInTheDocument();
    expect(screen.getByText("Quickest route to the suggested facility")).toBeInTheDocument();
    expect(
      screen.getByText("Starting point of each spatial unit (travel times are measured from here)"),
    ).toBeInTheDocument();
    // Only core units are offered as a starting place.
    expect(screen.queryByRole("option", { name: /Unit B1/ })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("How you travel"), "car");
    await waitFor(() => {
      expect(queries().at(-1)).toContain("mode=car");
    });
    // The request holds the four things asked for and nothing else.
    const names = [...new URL(queries().at(-1) ?? "", "http://x").searchParams.keys()].sort();
    expect(names).toEqual(["day", "mode", "service", "time", "unit"]);
  });

  it("says when nothing is open", async () => {
    stubApi({
      "GET /data-versions/1/layers/spatial_units": () => UNITS,
      "GET /data-versions/1/layers/facilities": () => FACILITIES,
      "GET /data-versions/1/catalog": () => CATALOG,
      "GET /find-service": () => ({
        package_id: "demo",
        package_version: "1.0.0",
        service: "S-HC",
        unit: "A3",
        mode: "walk",
        day: "su",
        time: "10:00",
        route_edge_ids: [],
        facilities: [facility("F1", "Centre 1", 30, false)],
      }),
    });
    renderWithSession(<FindServicePage />, { session: { activeDataVersion: DV as never } });
    expect(await screen.findByTestId("find-summary")).toHaveTextContent(
      "No facility that offers Home care is open at this time and reachable from Unit A3.",
    );
  });
});
