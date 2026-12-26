import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { jsonResponse, renderWithSession, stubApi } from "../test/utils";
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
  services: [
    { service_id: "S-HC", name: "Home care" },
    { service_id: "S-SD", name: "Social services desk" },
  ],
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
    less_burdened: false,
  };
}

/** The stubs of the page, with this answer of the service search. */
function stubSearch(
  answer: (query: URLSearchParams) => Record<string, unknown> | Promise<Response>,
) {
  const queries: URLSearchParams[] = [];
  const stub = stubApi({
    "GET /data-versions/1/layers/spatial_units": () => UNITS,
    "GET /data-versions/1/layers/facilities": () => FACILITIES,
    "GET /data-versions/1/catalog": () => CATALOG,
    "GET /find-service": () => {
      const input = stub.fetchMock.mock.lastCall?.[0];
      const query = new URL((input as Request).url).searchParams;
      queries.push(query);
      const answered = answer(query);
      if (answered instanceof Promise) return answered;
      return {
        package_id: "demo",
        package_version: "1.0.0",
        service: "S-HC",
        unit: "A3",
        mode: "walk",
        day: "mo",
        time: "10:00",
        extra_minutes: 0,
        burden_unavailable: null,
        route_edge_ids: [],
        ...answered,
      };
    },
  });
  return queries;
}

/** F1 is the nearest; F3, 7 minutes further, is less burdened. */
function byMinutes(query: URLSearchParams, preset = 0) {
  const extra = Number(query.get("extra_minutes") ?? preset);
  const further = extra >= 7;
  return {
    extra_minutes: extra,
    facilities: [
      { ...facility("F1", "Centre 1", 30, true), suggested: !further },
      { ...facility("F3", "Office 3", 37, true), suggested: further, less_burdened: further },
    ],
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
        extra_minutes: 0,
        burden_unavailable: null,
        route_edge_ids: [],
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
    expect(screen.getByText("Suggested facility")).toBeInTheDocument();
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

  it("asks for a less burdened facility within the minutes typed, and says it is an estimate", async () => {
    const queries = stubSearch((q) => byMinutes(q));
    renderWithSession(<FindServicePage />, { session: { activeDataVersion: DV as never } });
    const summary = await screen.findByTestId("find-summary");
    expect(summary).toHaveTextContent("Suggested: Centre 1, 30 min (walking).");
    expect(summary).not.toHaveTextContent("burdened");
    const field = screen.getByLabelText("Minutes I accept to go further");
    expect(field).toHaveValue(0);
    await userEvent.clear(field);
    await userEvent.type(field, "10");
    await waitFor(() => {
      expect(screen.getByTestId("find-summary")).toHaveTextContent(
        "Suggested: Office 3, 37 min (walking). It is less burdened than the nearest one.",
      );
    });
    expect(queries.at(-1)?.get("extra_minutes")).toBe("10");
    expect(screen.getByTestId("find-summary")).toHaveTextContent(
      "an estimate for a typical week, not today's queue. If everyone goes to the same facility, its picture changes.",
    );
    const row = screen.getByRole("row", { name: /Office 3/ });
    expect(row).toHaveTextContent("Suggested less burdened");
    expect(screen.getAllByTestId("less-burdened")).toHaveLength(1);
    expect(document.body).not.toHaveTextContent("has places");
  });

  it("starts from the municipality's default and does not send what is not whole minutes", async () => {
    const queries = stubSearch((q) => byMinutes(q, 10));
    renderWithSession(<FindServicePage />, { session: { activeDataVersion: DV as never } });
    expect(await screen.findByTestId("find-summary")).toHaveTextContent("Office 3");
    const field = screen.getByLabelText("Minutes I accept to go further");
    expect(field).toHaveValue(10);
    expect(queries.at(-1)?.has("extra_minutes")).toBe(false);
    const sent = queries.length;
    await userEvent.clear(field);
    expect(field).toHaveAccessibleDescription(
      "Type whole minutes, 0 or more. The suggestion below is still for 10.",
    );
    await userEvent.type(field, "-3");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(queries).toHaveLength(sent);
  });

  it.each(["", "-3"])(
    "answers the question on the screen while the minutes are invalid (%j)",
    async (typed) => {
      // By car 7 min; walking 42 min. Office 3 does not offer the social services desk.
      const queries = stubSearch((q) => {
        const minutes = q.get("mode") === "car" ? 7 : 42;
        const all = [
          { ...facility("F1", "Centre 1", minutes, true), suggested: true },
          facility("F3", "Office 3", 50, true),
        ];
        return {
          extra_minutes: Number(q.get("extra_minutes")),
          facilities: q.get("service") === "S-SD" ? all.slice(0, 1) : all,
        };
      });
      renderWithSession(<FindServicePage />, { session: { activeDataVersion: DV as never } });
      await screen.findByTestId("find-summary");
      const field = screen.getByLabelText("Minutes I accept to go further");
      await userEvent.clear(field);
      await userEvent.type(field, "10");
      await userEvent.selectOptions(screen.getByLabelText("How you travel"), "car");
      expect(await screen.findByText(/Centre 1, 7 min \(car\)/)).toBeInTheDocument();
      await userEvent.clear(field);
      if (typed) await userEvent.type(field, typed);
      expect(field).toHaveAttribute("aria-invalid", "true");

      await userEvent.selectOptions(screen.getByLabelText("How you travel"), "walk");
      expect(await screen.findByText(/Centre 1, 42 min \(walking\)/)).toBeInTheDocument();
      expect(queries.at(-1)?.get("extra_minutes")).toBe("10");
      await userEvent.selectOptions(screen.getByLabelText("Service"), "S-SD");
      const table = await screen.findByRole("table", { name: /Social services desk/ });
      expect(within(table).queryByRole("row", { name: /Office 3/ })).toBeNull();
      expect(field).toHaveAccessibleDescription(/The suggestion below is still for 10\./);
    },
  );

  it("shows no answer until the one to the question on the screen arrives, nor when it fails", async () => {
    let answerCar: (response: Response) => void = () => undefined;
    const car = new Promise<Response>((resolve) => {
      answerCar = resolve;
    });
    stubSearch((q) => (q.get("mode") === "car" ? car : byMinutes(q)));
    renderWithSession(<FindServicePage />, { session: { activeDataVersion: DV as never } });
    await screen.findByTestId("find-summary");
    await userEvent.selectOptions(screen.getByLabelText("How you travel"), "car");
    expect(screen.queryByTestId("find-summary")).toBeNull();
    expect(screen.queryByTestId("find-list")).toBeNull();
    expect(screen.getByLabelText("Minutes I accept to go further")).toHaveValue(0);
    answerCar(jsonResponse({ detail: "no answer" }, 500));
    expect(await screen.findByRole("alert")).toHaveTextContent("no answer");
    expect(screen.queryByTestId("find-summary")).toBeNull();
  });

  it("says why when the burden is not known", async () => {
    stubSearch((q) => ({ ...byMinutes(q), burden_unavailable: "no_run" }));
    renderWithSession(<FindServicePage />, { session: { activeDataVersion: DV as never } });
    expect(await screen.findByTestId("find-summary")).toHaveTextContent(
      "no finished run of the current situation on the active data gives it. So the nearest one is suggested.",
    );
  });
});
