import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router";
import { describe, expect, it, vi } from "vitest";

import type { Session } from "../app/session";
import { jsonResponse, renderWithSession, SESSION, stubApi } from "../test/utils";
import { ScenarioEditorPage } from "./ScenarioEditorPage";

vi.mock("../map/MapView", () => ({ MapView: () => <div data-testid="map" /> }));

const DV = {
  id: 1,
  package_id: "demo-study-area-a",
  version: "1.0.0",
  schema_version: "1.0",
  created: "2026-11-24",
  active: true,
  imported_at: "2026-11-24T00:00:00Z",
  synthetic: true,
  study_area: {},
  changelog: [],
  processing_notes: [],
  sources: [],
  coverage: [],
  edge_effect_units: [],
};

const EMPTY = { type: "FeatureCollection", features: [] };
const EDGES = {
  type: "FeatureCollection",
  features: [
    { type: "Feature", id: "E01", properties: { closable: false }, geometry: null },
    {
      type: "Feature",
      id: "E02",
      properties: { closable: true, from_node_id: "N-A2", to_node_id: "N-A3" },
      geometry: null,
    },
  ],
};

interface Draft {
  name: string;
  body: { closed_edges: unknown; rationing: unknown };
}

function api(validate: (draft: Draft) => unknown) {
  return stubApi({
    "GET /data-versions/1/layers/network_edges": () => EDGES,
    "GET /data-versions/1/layers/.*": () => EMPTY,
    "GET /data-versions/1/catalog": () => ({ groups: [], services: [] }),
    "POST /scenarios/validate": (_, init) => validate(JSON.parse(init.body ?? "{}") as Draft),
  });
}

describe("ScenarioEditorPage", () => {
  it("validates live and keeps Save disabled while invalid", async () => {
    const { calls } = api((draft) =>
      draft.name
        ? draft.body.closed_edges && !draft.body.rationing
          ? {
              valid: false,
              errors: [
                {
                  loc: ["body", "body"],
                  msg: "a disruption scenario must state its rationing case (OQ-24)",
                },
              ],
              problems: [],
            }
          : { valid: true, errors: [], problems: [] }
        : {
            valid: false,
            errors: [{ loc: ["body", "name"], msg: "String should have at least 1 character" }],
            problems: [],
          },
    );
    renderWithSession(<ScenarioEditorPage />, { session: { activeDataVersion: DV } });
    const save = screen.getByRole("button", { name: "Save" });

    expect(await screen.findByTestId("validation-errors")).toHaveTextContent(
      "name: String should have at least 1 character",
    );
    expect(save).toBeDisabled();

    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Close E02");
    await userEvent.click(screen.getByText("Facilities and edges (text list)"));
    await userEvent.click(await screen.findByRole("button", { name: "Close edge E02" }));
    expect(screen.getByTestId("change-list")).toHaveTextContent("Closed edges: E02");
    await waitFor(() => {
      expect(screen.getByTestId("validation-errors")).toHaveTextContent("rationing case (OQ-24)");
    });
    expect(save).toBeDisabled();

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Rationing case (OQ-24)" }),
      "uniform",
    );
    expect(await screen.findByTestId("validation-ok")).toBeInTheDocument();
    expect(save).toBeEnabled();
    const last = calls.filter((c) => c.path === "/scenarios/validate").at(-1)?.body as Draft;
    expect(last.body.closed_edges).toEqual({
      edge_ids: ["E02"],
      modes: ["walk", "car"],
      directions: {},
    });
    expect(screen.getByRole("button", { name: "Close edge E01" })).toBeDisabled();

    // One way only (ADR 0024): from N-A2 to N-A3, the edge's drawing order.
    await userEvent.selectOptions(screen.getByRole("combobox", { name: /^Closed/ }), "inDirection");
    expect(screen.getByTestId("one-way-closures")).toHaveTextContent("One way only: E02");
    await waitFor(() => {
      const sent = calls.filter((c) => c.path === "/scenarios/validate").at(-1)?.body as {
        body: { closed_edges: { directions?: Record<string, string> } | null };
      };
      expect(sent.body.closed_edges?.directions).toEqual({ E02: "inDirection" });
    });
    expect(screen.getByRole("option", { name: "only from N-A3 to N-A2" })).toBeInTheDocument();
  });

  it("shows reference problems returned by the backend", async () => {
    api(() => ({
      valid: false,
      errors: [],
      problems: ["facility F4: closed or missing in data 1.0.0"],
    }));
    renderWithSession(<ScenarioEditorPage />, { session: { activeDataVersion: DV } });
    expect(await screen.findByTestId("validation-errors")).toHaveTextContent(
      "facility F4: closed or missing",
    );
  });
});

describe("ScenarioEditorPage placeholders", () => {
  it("keeps network and population changes it cannot edit yet, and says which take effect", async () => {
    const network = {
      edge_changes: [
        { edge_id: "E01", mode: "walk", quantity: "travel_time", change: "relative", amount: -20 },
      ],
      new_edges: [],
    };
    const population = [{ unit_id: "A1", group_id: "G-OLD", change: "absolute", amount: 10 }];
    const { calls } = stubApi({
      "GET /scenarios/s1": () => ({
        id: "s1",
        can_edit: true,
        visibility: "private",
        is_baseline: false,
        latest_version: 1,
        problems: [],
        name: "Placeholders",
        description: "",
        owner: "analyst",
        owner_id: 1,
        created_at: "2026-11-25T00:00:00Z",
        latest_run: null,
        latest_run_other_data: null,
        data_version: { id: 1, package_id: "demo-study-area-a", version: "1.0.0" },
        current: {
          version: 1,
          name: "Placeholders",
          description: "",
          created_at: "2026-11-25T00:00:00Z",
          created_by: "analyst",
          data_version: { id: 1, package_id: "demo-study-area-a", version: "1.0.0" },
          body: { schema_version: "1.0", network_changes: network, population_changes: population },
        },
      }),
      "GET /data-versions/1/layers/network_edges": () => EDGES,
      "GET /data-versions/1/layers/.*": () => EMPTY,
      "GET /data-versions/1/catalog": () => ({ groups: [], services: [] }),
      "POST /scenarios/validate": () => ({ valid: true, errors: [], problems: [] }),
    });
    renderWithSession(<ScenarioEditorPage />, {
      path: "/scenarios/s1",
      route: "/scenarios/:scenarioId",
      session: { activeDataVersion: DV },
    });
    expect(await screen.findByTestId("network-changes")).toHaveTextContent(
      "Other network changes (new edges, changes of travel time in minutes or of speed): 1. They change the travel times",
    );
    expect(screen.getByTestId("recorded-only")).toHaveTextContent(
      "Population changes: 1. Recorded only",
    );
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), " v2");
    await waitFor(() => {
      const sent = calls.filter((c) => c.path === "/scenarios/validate").at(-1)?.body as {
        body: { network_changes: unknown; population_changes: unknown };
      };
      expect(sent.body.network_changes).toEqual(network);
      expect(sent.body.population_changes).toEqual(population);
    });
  });
});

describe("ScenarioEditorPage visibility and data version", () => {
  it("says who sees a private scenario and when it was made on other data", async () => {
    const scenario = {
      id: "s2",
      can_edit: true,
      visibility: "private",
      is_baseline: false,
      latest_version: 1,
      problems: [],
      name: "Old data",
      description: "",
      owner: "analyst",
      owner_id: 1,
      created_at: "2026-11-25T00:00:00Z",
      updated_at: "2026-11-25T00:00:00Z",
      latest_run: null,
      latest_run_other_data: {
        id: "r-old",
        status: "succeeded",
        progress: 100,
        data_version_id: 1,
        package_version: "1.0.0",
        created_at: "2026-11-25T00:00:00Z",
      },
      data_version: { id: 1, package_id: "demo-study-area-a", version: "1.0.0", active: false },
      versions: [1],
      current: {
        scenario_id: "s2",
        version: 1,
        name: "Old data",
        description: "",
        schema_version: "1.0",
        created_at: "2026-11-25T00:00:00Z",
        created_by: "analyst",
        data_version: { id: 1, package_id: "demo-study-area-a", version: "1.0.0", active: false },
        body: { schema_version: "1.0" },
      },
    };
    stubApi({
      "GET /scenarios/s2": () => scenario,
      "GET /data-versions/2/layers/.*": () => EMPTY,
      "GET /data-versions/2/catalog": () => ({ groups: [], services: [] }),
      "POST /scenarios/validate": () => ({ valid: true, errors: [], problems: [] }),
    });
    renderWithSession(<ScenarioEditorPage />, {
      path: "/scenarios/s2",
      route: "/scenarios/:scenarioId",
      session: { activeDataVersion: { ...DV, id: 2, version: "1.1.0" } },
    });
    expect(await screen.findByTestId("data-differs")).toHaveTextContent(
      "Created against data 1.0.0; active data is 1.1.0.",
    );
    expect(screen.getByTestId("visibility-hint")).toHaveTextContent(
      "Private: visible to you and to administrators.",
    );
    expect(screen.getByRole("link", { name: /Latest run on data 1.0.0/ })).toHaveAttribute(
      "href",
      "/runs/r-old",
    );
  });
});

describe("ScenarioEditorPage new facility (#78)", () => {
  it("asks for the source level of every input it is given", async () => {
    stubApi({
      "GET /data-versions/1/layers/network_nodes": () => ({
        type: "FeatureCollection",
        features: [{ type: "Feature", id: "N-A5", properties: {}, geometry: null }],
      }),
      "GET /data-versions/1/layers/.*": () => EMPTY,
      "GET /data-versions/1/catalog": () => ({
        groups: [],
        services: [{ service_id: "S-SD", name: "Desk", service_unit: "appointment" }],
      }),
      "POST /scenarios/validate": () => ({ valid: true, errors: [], problems: [] }),
    });
    renderWithSession(<ScenarioEditorPage />, { session: { activeDataVersion: DV } });
    const user = userEvent.setup();
    await user.click(await screen.findByText("Add a new facility"));
    await user.type(screen.getByLabelText("Facility name"), "New desk");
    await user.type(screen.getByLabelText("places"), "5");
    const add = screen.getByRole("button", { name: "Add facility" });
    expect(add).toBeDisabled();
    expect(screen.getByText("Choose the source level of every input you give.")).toBeVisible();
    await user.selectOptions(screen.getByLabelText("Source level of places"), "expert");
    expect(add).toBeEnabled();
  });
});

describe("ScenarioEditorPage slower roads (#199)", () => {
  it("makes the ticked roads slower for one mode and lists them as one change", async () => {
    const { calls } = api(() => ({ valid: true, errors: [], problems: [] }));
    renderWithSession(<ScenarioEditorPage />, { session: { activeDataVersion: DV } });
    const user = userEvent.setup();
    await user.click(await screen.findByText("Slower roads (accessibility change, scenario D)"));
    await user.click(screen.getByRole("checkbox", { name: "E02" }));
    await user.click(screen.getByRole("checkbox", { name: "E01" }));
    await user.click(screen.getByRole("button", { name: "Make 2 roads slower" }));
    expect(screen.getByTestId("slower-roads")).toHaveTextContent(
      "Roads E01, E02 take 20 % longer by car",
    );
    await waitFor(() => {
      const last = [...calls].reverse().find((c) => c.path === "/scenarios/validate");
      const body = last?.body as { body: { network_changes: { edge_changes: unknown[] } } };
      expect(body.body.network_changes.edge_changes).toEqual([
        { edge_id: "E01", mode: "car", quantity: "travel_time", change: "relative", amount: 20 },
        { edge_id: "E02", mode: "car", quantity: "travel_time", change: "relative", amount: 20 },
      ]);
    });
    await user.click(screen.getByRole("button", { name: "Remove" }));
    expect(screen.queryByTestId("slower-roads")).toBeNull();
  });
});

describe("ScenarioEditorPage save and run (#187)", () => {
  const VALID = () => ({ valid: true, errors: [], problems: [] });

  function saved(id: string, version: number) {
    const data = { id: 1, package_id: "demo-study-area-a", version: "1.0.0", active: true };
    return {
      id,
      can_edit: true,
      visibility: "private",
      is_baseline: false,
      latest_version: version,
      problems: [],
      name: "Close E02",
      description: "",
      owner: "analyst",
      owner_id: 1,
      latest_run: null,
      latest_run_other_data: null,
      data_version: data,
      current: { version, name: "Close E02", description: "", data_version: data, body: {} },
    };
  }

  /** The editor of an existing scenario "s1" (version 1), or of a new one, plus a run page. */
  function open(
    routes: Parameters<typeof stubApi>[0],
    { path = "/scenarios/s1", session = {} }: { path?: string; session?: Partial<Session> } = {},
  ) {
    const { calls } = stubApi({
      "GET /data-versions/1/layers/.*": () => EMPTY,
      "GET /data-versions/1/catalog": () => ({ groups: [], services: [] }),
      "POST /scenarios/validate": VALID,
      "GET /scenarios/s1": () => saved("s1", 1),
      ...routes,
    });
    renderWithSession(
      <Routes>
        <Route path="/scenarios/new" element={<ScenarioEditorPage />} />
        <Route path="/scenarios/:scenarioId" element={<ScenarioEditorPage />} />
        <Route path="/runs/:runId" element={<RunAddress />} />
      </Routes>,
      { path, route: "*", session: { activeDataVersion: DV, ...session } },
    );
    const writes = () =>
      calls.filter((c) => c.method !== "GET" && c.path !== "/scenarios/validate");
    return { writes };
  }

  function RunAddress() {
    const { pathname, state } = useLocation() as { pathname: string; state: unknown };
    return (
      <p data-testid="run-address">
        {pathname} {JSON.stringify(state)}
      </p>
    );
  }

  const button = () => screen.findByRole("button", { name: "Save and run" });

  async function edit() {
    await screen.findByDisplayValue("Close E02");
    await userEvent.type(screen.getByRole("textbox", { name: "Description" }), "x");
  }

  /** Click the button once the live validation has answered. */
  async function saveAndRun() {
    await screen.findByText("The scenario is valid for the active data.");
    await userEvent.click(await button());
  }

  it("saves a new version, queues its run with the chosen settings and opens the run", async () => {
    const { writes } = open({
      "PUT /scenarios/s1": () => saved("s1", 2),
      "POST /runs": () => jsonResponse({ id: "r2", reused: false }, 201),
    });
    await screen.findByText("The scenario is valid for the active data.");
    expect(await button()).toBeDisabled(); // no changes yet
    await edit();
    await userEvent.clear(screen.getByLabelText("Random seed"));
    await userEvent.type(screen.getByLabelText("Random seed"), "7");
    expect(await button()).toBeEnabled();
    await userEvent.dblClick(await button());
    expect(await screen.findByTestId("run-address")).toHaveTextContent("/runs/r2");
    expect(writes().map((c) => `${c.method} ${c.path}`)).toEqual([
      "PUT /scenarios/s1",
      "POST /runs",
    ]);
    expect(writes()[0]?.body).toMatchObject({ name: "Close E02", description: "x" });
    expect(writes()[1]?.body).toEqual({ scenario_id: "s1", seed: 7, force: false, config: {} });
  });

  it("creates a new scenario and runs it", async () => {
    const { writes } = open(
      {
        "POST /scenarios": () => jsonResponse(saved("s1", 1), 201),
        "POST /runs": () => jsonResponse({ id: "r1", reused: false }, 201),
      },
      { path: "/scenarios/new" },
    );
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Close E02");
    await saveAndRun();
    expect(await screen.findByTestId("run-address")).toHaveTextContent("/runs/r1");
    expect(writes().map((c) => c.path)).toEqual(["/scenarios", "/runs"]);
    expect(writes()[1]?.body).toMatchObject({ scenario_id: "s1", force: false });
  });

  it("opens the identical run the server answers with", async () => {
    open({
      "PUT /scenarios/s1": () => saved("s1", 2),
      "POST /runs": () =>
        jsonResponse({ id: "r-earlier", reused: true, reused_for_version: 2 }, 200),
    });
    await edit();
    await saveAndRun();
    expect(await screen.findByTestId("run-address")).toHaveTextContent(
      '/runs/r-earlier {"reusedForVersion":2}',
    );
  });

  it("runs nothing when saving fails, and shows the message", async () => {
    const { writes } = open({
      "PUT /scenarios/s1": () =>
        jsonResponse(
          {
            detail: {
              message: "The scenario does not match the active data",
              problems: ["facility F4: closed or missing in data 1.0.0"],
            },
          },
          422,
        ),
    });
    await edit();
    await saveAndRun();
    expect(await screen.findByRole("alert")).toHaveTextContent("facility F4: closed or missing");
    expect(writes().map((c) => c.path)).toEqual(["/scenarios/s1"]);
    expect(await button()).toBeEnabled(); // the changes are still there, to correct and retry
  });

  it("keeps the saved version when only the run cannot start", async () => {
    open({
      "PUT /scenarios/s1": () => saved("s1", 2),
      "POST /runs": () => jsonResponse({ detail: "no worker" }, 409),
    });
    await edit();
    await saveAndRun();
    expect(await screen.findByRole("alert")).toHaveTextContent("no worker");
    expect(screen.getByText("Saved as version 2.")).toBeVisible();
    expect(await button()).toBeDisabled();
    expect(screen.getByRole("button", { name: "Run this version" })).toBeEnabled();
  });

  it("is greyed out while the scenario is not valid", async () => {
    open({
      "POST /scenarios/validate": () => ({ valid: false, errors: [], problems: ["not valid"] }),
    });
    await edit();
    expect(await screen.findByTestId("validation-errors")).toBeVisible();
    expect(await button()).toBeDisabled();
  });

  it("is not shown to viewers", async () => {
    open(
      { "GET /scenarios/s1": () => ({ ...saved("s1", 1), can_edit: false }) },
      { session: { user: { ...SESSION.user, role: "viewer" } as Session["user"] } },
    );
    expect(await screen.findByText(/^Read only:/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Save and run" })).toBeNull();
  });
});
