import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Schemas } from "../api/client";
import type { Session } from "../app/session";
import type { MapLayer } from "../map/MapView";
import { CATALOG, MapRecorder, UNITS, indicator } from "../test/results";
import { jsonResponse, renderWithSession, SESSION, stubApi } from "../test/utils";
import { ScenarioEditorPage } from "./ScenarioEditorPage";

// The preview of the changes in the scenario editor (#157; ADR 0017, "Previews").

const recorder = vi.hoisted(() => ({ current: null as MapRecorder | null }));

vi.mock("../map/MapView", () => ({
  MapView: ({ label, layers }: { label: string; layers: MapLayer[] }) => {
    recorder.current?.record(label, layers);
    return <div data-testid="map" />;
  },
}));

const DV = {
  id: 1,
  package_id: "demo-study-area-a",
  version: "1.0.0",
  active: true,
} as unknown as Schemas["DataVersionOut"];

const EMPTY = { type: "FeatureCollection", features: [] };
const EDGES = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      id: "E02",
      properties: { closable: true, from_node_id: "N-A2", to_node_id: "N-A3" },
      geometry: null,
    },
  ],
};
const VALID = { valid: true, errors: [], problems: [] };

function preview(id: string, extra: Partial<Schemas["ScenarioPreviewOut"]> = {}) {
  return {
    id,
    status: "succeeded",
    progress: 100,
    error: null,
    created_at: "2026-12-26T00:00:00Z",
    started_at: null,
    finished_at: null,
    data_version_id: 1,
    package_id: "demo",
    package_version: "1.0.0",
    model_id: "paper1-service-gap",
    model_version: "0",
    diagnostic: false,
    all_residents: false,
    seed: 1,
    n_samples: 1000,
    w_form: "gaussian",
    interval_quantiles: [0.05, 0.95],
    parameter_set_version: "demo 1.0.0+local.0",
    parameter_set_sha256: "sha-1",
    reference_period: "week",
    current_situation_run_id: "r0",
    indicators: [{ ...indicator("service_gap", "service units per week"), better: "lower" }],
    diagnostics: {},
    kept_minutes: 15,
    ...extra,
  };
}

function row(unit: string, extra: Partial<Schemas["ResultRow"]> = {}) {
  return {
    unit_id: unit,
    unit_name: `Unit ${unit}`,
    group_id: "G1",
    service_id: "S1",
    time_label: "T0",
    indicator: "service_gap",
    mean: 5,
    median: 5,
    low: 2,
    high: 9,
    baseline: 8,
    baseline_low: 4,
    baseline_high: 12,
    difference: -3,
    edge_effect_warning: false,
    ...extra,
  };
}

/** The editor of a new scenario, with stubbed answers of the server. */
function open(
  routes: Parameters<typeof stubApi>[0] = {},
  options: Parameters<typeof renderWithSession>[1] = {},
) {
  let created = 0;
  const { calls } = stubApi({
    ...routes,
    "POST /previews": routes["POST /previews"] ?? (() => preview(`p${String(++created)}`)),
    "GET /previews/[^/]+/results":
      routes["GET /previews/[^/]+/results"] ?? (() => [row("U1"), row("U2")]),
    "GET /previews/[^/]+":
      routes["GET /previews/[^/]+"] ?? ((path) => preview(path.split("/")[2] ?? "")),
    "DELETE /previews/.*": () => new Response(null, { status: 204 }),
    "GET /data-versions/active": routes["GET /data-versions/active"] ?? (() => DV),
    "GET /parameter-set": routes["GET /parameter-set"] ?? (() => ({ sha256: "sha-1" })),
    "GET /data-versions/1/layers/network_edges": () => EDGES,
    "GET /data-versions/1/layers/spatial_units": () => UNITS,
    "GET /data-versions/1/layers/.*": () => EMPTY,
    "GET /data-versions/1/catalog": () => CATALOG,
    "POST /scenarios/validate": routes["POST /scenarios/validate"] ?? (() => VALID),
  });
  const view = renderWithSession(<ScenarioEditorPage />, {
    ...options,
    session: { activeDataVersion: DV, ...options.session },
  });
  const sent = (method: string, path = "/previews") =>
    calls.filter((c) => c.method === method && c.path.startsWith(path));
  return { ...view, sent };
}

const button = () => screen.findByRole("button", { name: "Preview" });

async function press() {
  await waitFor(async () => {
    expect(await button()).toBeEnabled();
  });
  await userEvent.click(await button());
}

async function closeRoad() {
  await userEvent.click(screen.getByText("Facilities and edges (text list)"));
  await userEvent.click(await screen.findByRole("button", { name: "Close edge E02" }));
}

/** The browser says that this tab is on the screen again. */
function comeBack() {
  act(() => {
    fireEvent(document, new Event("visibilitychange"));
  });
}

beforeEach(() => {
  recorder.current = new MapRecorder();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("Preview in the scenario editor", () => {
  it("shows the label, the number of draws, the map and a range for every value", async () => {
    const { sent } = open();
    await closeRoad();
    await press();

    const panel = await screen.findByTestId("scenario-preview");
    expect(within(panel).getByTestId("preview-label")).toHaveTextContent(
      "This is a preview: it is not saved",
    );
    expect(within(panel).getByTestId("preview-label")).toHaveTextContent(
      "A report or a decision needs a saved run.",
    );
    expect(await within(panel).findByTestId("preview-draws")).toHaveTextContent(
      "Computed with 1,000 draws, as many as a run (random seed 1, data 1.0.0).",
    );
    const table = within(panel).getByTestId("results-table");
    for (const unit of ["U1", "U2"]) {
      const cells = within(within(table).getByRole("row", { name: new RegExp(unit) }));
      const values = cells.getAllByTestId("interval").map((v) => v.textContent);
      expect(values).toEqual(["5 per week (most likely 2–9)", "8 per week (most likely 4–12)"]);
      expect(cells.getByTestId("changed")).toHaveTextContent("−3 per week (better)");
    }
    expect(
      recorder.current?.fill(
        "Map of the preview: values of the chosen indicator with the changes on the screen, per spatial unit of the municipality",
        "U1",
      ),
    ).toBeTruthy();
    expect(within(panel).queryByTestId("preview-outdated")).toBeNull();

    // Sent as a run of the same screen would use them; nothing is saved.
    const [asked] = sent("POST");
    expect(asked?.body).toMatchObject({
      seed: 1,
      config: {},
      body: { closed_edges: { edge_ids: ["E02"], modes: ["walk", "car"] } },
    });
    expect((asked?.body as { editor_id: string }).editor_id).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
    );
    expect(sent("POST", "/scenarios").filter((c) => c.path !== "/scenarios/validate")).toEqual([]);
    expect(sent("POST", "/runs")).toEqual([]);
  });

  it("says that it is waiting, then its progress, and can be cancelled", async () => {
    let status: "queued" | "running" = "queued";
    const { sent } = open({
      "POST /previews": () => preview("p1", { status: "queued", progress: 0 }),
      "GET /previews/[^/]+": () => preview("p1", { status, progress: 40 }),
    });
    await press();
    expect(await screen.findByTestId("preview-status")).toHaveTextContent(
      "The preview is waiting: it starts when the calculations before it finish.",
    );
    status = "running";
    await waitFor(
      () => {
        expect(screen.getByTestId("preview-status")).toHaveTextContent(
          "Computing the preview: 40 % done",
        );
      },
      { timeout: 3000 },
    );
    expect(screen.queryByTestId("preview-results")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Cancel preview" }));
    expect(screen.queryByTestId("scenario-preview")).toBeNull();
    expect(sent("DELETE").map((c) => c.path)).toEqual(["/previews/p1"]);
  });

  it("is out of date after a change, and a new preview from the same editor replaces it", async () => {
    const { sent } = open();
    await press();
    await screen.findByTestId("preview-draws");
    await closeRoad();
    expect(await screen.findByTestId("preview-outdated")).toHaveTextContent(
      "Out of date: you changed something after this preview.",
    );
    // The change undone: the numbers are again those of the screen.
    await userEvent.click(screen.getByRole("button", { name: "Reopen edge E02" }));
    expect(screen.queryByTestId("preview-outdated")).toBeNull();
    // Only the changes count, not the name of the scenario.
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "x");
    expect(screen.queryByTestId("preview-outdated")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Close edge E02" }));
    await press();
    await waitFor(() => {
      expect(screen.queryByTestId("preview-outdated")).toBeNull();
    });
    expect(await screen.findByTestId("preview-draws")).toBeVisible();
    const editors = sent("POST").map((c) => (c.body as { editor_id: string }).editor_id);
    expect(editors).toHaveLength(2);
    expect(editors[0]).toBe(editors[1]);
  });

  it("is out of date when the parameter set or the active data change", async () => {
    let sha256 = "sha-1";
    let active = 1;
    open({
      "GET /parameter-set": () => ({ sha256 }),
      "GET /data-versions/active": () => ({ ...DV, id: active }),
    });
    await press();
    await screen.findByTestId("preview-draws");
    comeBack();
    expect(screen.queryByTestId("preview-outdated")).toBeNull();
    sha256 = "sha-2";
    await waitFor(() => {
      comeBack();
      expect(screen.getByTestId("preview-outdated")).toHaveTextContent(
        "Out of date: the parameter set changed after this preview.",
      );
    });
    active = 2;
    await waitFor(() => {
      comeBack();
      expect(screen.getByTestId("preview-outdated")).toHaveTextContent(
        "Out of date: the active data changed after this preview.",
      );
    });
  });

  it("keeps a finished preview by reading it, and says so when it is gone", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let gone = false;
    const { sent } = open({
      "GET /previews/[^/]+": () =>
        gone
          ? jsonResponse(
              {
                detail: "preview not found: it was replaced or deleted; start a new preview",
              },
              404,
            )
          : preview("p1"),
    });
    await press();
    await screen.findByTestId("preview-draws");
    const readings = () => sent("GET", "/previews/p1").filter((c) => c.path === "/previews/p1");
    const before = readings().length;
    await act(() => vi.advanceTimersByTimeAsync(61_000));
    expect(readings().length).toBe(before + 1);

    gone = true;
    await act(() => vi.advanceTimersByTimeAsync(61_000));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The preview was not found: it was replaced or deleted. Start a new preview.",
    );
    expect(screen.queryByTestId("scenario-preview")).toBeNull(); // no numbers without a preview
  });

  it("is deleted when the editor closes, also while it is being started", async () => {
    const first = open();
    await press();
    await screen.findByTestId("preview-draws");
    expect(first.sent("DELETE")).toEqual([]);
    first.unmount();
    await waitFor(() => {
      expect(first.sent("DELETE").map((c) => c.path)).toEqual(["/previews/p1"]);
    });

    let answer: (value: unknown) => void = () => undefined;
    const second = open({
      "POST /previews": () =>
        new Promise((resolve) => {
          answer = resolve;
        }),
    });
    await press();
    await waitFor(() => {
      expect(second.sent("POST")).toHaveLength(1);
    });
    second.unmount();
    expect(second.sent("DELETE")).toEqual([]);
    answer(preview("late"));
    await waitFor(() => {
      expect(second.sent("DELETE").map((c) => c.path)).toEqual(["/previews/late"]);
    });
  });

  /** Two previews of which the second is answered when `answer` is called. */
  function slowSecond(routes: Parameters<typeof open>[0] = {}) {
    let answer: (response?: Response) => void = () => {};
    let created = 0;
    const view = open({
      ...routes,
      "POST /previews": () =>
        ++created === 1
          ? preview("p1")
          : new Promise<Response>((resolve) => {
              answer = (response = jsonResponse(preview("p2"))) => {
                resolve(response);
              };
            }),
    });
    return {
      ...view,
      answer: async (response?: Response) => {
        await act(async () => {
          answer(response);
          await Promise.resolve();
        });
      },
    };
  }

  it("does not call the replaced preview an error while the new one is on its way", async () => {
    let replaced = false;
    const { answer, sent } = slowSecond({
      "GET /previews/[^/]+": (path) =>
        replaced && path.endsWith("/p1")
          ? jsonResponse({ detail: "preview not found: it was replaced or deleted" }, 404)
          : preview(path.split("/")[2] ?? ""),
    });
    await press();
    await screen.findByTestId("preview-draws");
    await press();
    replaced = true;
    const before = sent("GET", "/previews/p1").length;
    comeBack();
    await waitFor(() => {
      expect(sent("GET", "/previews/p1").length).toBeGreaterThan(before);
    });
    expect(await screen.findByText("Starting the preview…")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
    await answer();
    expect(await screen.findByTestId("preview-draws")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it.each([200, 404])(
    "shows the new preview when a late answer (%i) of the old one comes with it",
    async (status) => {
      let late: (() => void) | undefined;
      let hold = false;
      const { answer, sent } = slowSecond({
        "GET /previews/[^/]+": (path) =>
          hold && path.endsWith("/p1")
            ? new Promise<Response>((resolve) => {
                late = () => {
                  resolve(
                    status === 200
                      ? jsonResponse(preview("p1"))
                      : jsonResponse({ detail: "preview not found" }, 404),
                  );
                };
              })
            : preview(path.split("/")[2] ?? "", { seed: path.endsWith("/p2") ? 2 : 1 }),
      });
      await press();
      await screen.findByTestId("preview-draws");
      hold = true;
      comeBack();
      await waitFor(() => {
        expect(late).toBeDefined();
      });
      await press();
      await act(async () => {
        const answered = answer();
        late?.();
        await answered;
      });
      await waitFor(() => {
        expect(screen.getByTestId("preview-draws")).toHaveTextContent("random seed 2");
      });
      expect(sent("GET", "/previews/p2").length).toBeGreaterThan(0);
      expect(screen.queryByRole("alert")).toBeNull();
    },
  );

  it("stays closed when it is closed while a new one is on its way", async () => {
    const { answer, sent } = slowSecond();
    await press();
    await screen.findByTestId("preview-draws");
    await press();
    await userEvent.click(screen.getByRole("button", { name: "Close preview" }));
    expect(screen.queryByText("Starting the preview…")).toBeNull();
    await answer();
    await waitFor(() => {
      expect(sent("DELETE").map((c) => c.path)).toEqual(["/previews/p1", "/previews/p2"]);
    });
    expect(screen.queryByTestId("scenario-preview")).toBeNull();
    expect(await button()).toBeEnabled();
  });

  it("says nothing of a refusal that comes after the preview was closed", async () => {
    const { answer } = slowSecond();
    await press();
    await screen.findByTestId("preview-draws");
    await press();
    await userEvent.click(screen.getByRole("button", { name: "Close preview" }));
    await answer(jsonResponse({ detail: "the scenario does not match the data" }, 422));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByTestId("scenario-preview")).toBeNull();
    expect(await button()).toBeEnabled();
  });

  it("is deleted when the browser leaves the page", async () => {
    const { sent } = open();
    await press();
    await screen.findByTestId("preview-draws");
    fireEvent(window, new Event("pagehide"));
    await waitFor(() => {
      expect(sent("DELETE").map((c) => c.path)).toEqual(["/previews/p1"]);
    });
  });

  it("shows why changes are refused, and keeps the earlier preview", async () => {
    let refuse = false;
    open({
      "POST /previews": () =>
        refuse
          ? jsonResponse(
              {
                detail: {
                  message: "The scenario does not match the active data",
                  problems: ["facility F4: closed or missing in data 1.0.0"],
                },
              },
              422,
            )
          : preview("p1"),
    });
    await press();
    await screen.findByTestId("preview-draws");
    refuse = true;
    await press();
    expect(await screen.findByRole("alert")).toHaveTextContent("facility F4: closed or missing");
    expect(screen.getByTestId("preview-draws")).toBeVisible();
  });

  it("says why it failed", async () => {
    open({
      "GET /previews/[^/]+": () =>
        preview("p1", {
          status: "failed",
          error: "The platform was updated while the preview was waiting. Start it again.",
        }),
    });
    await press();
    expect(await screen.findByRole("alert")).toHaveTextContent("The preview failed: The platform");
    expect(screen.queryByTestId("preview-results")).toBeNull();
  });

  it("says when there is no difference to show, and what does not count yet", async () => {
    const none = { baseline: null, baseline_low: null, baseline_high: null, difference: null };
    open({
      "GET /previews/[^/]+": () =>
        preview("p1", {
          current_situation_run_id: null,
          diagnostics: { recorded_only: ["severity of F1 (recorded only)"] },
        }),
      "GET /previews/[^/]+/results": () => [row("U1", none)],
    });
    await press();
    expect(await screen.findByTestId("preview-difference-note")).toHaveTextContent(
      "No difference is shown: there is no finished run of the current situation",
    );
    expect(screen.queryByTestId("changed")).toBeNull();
    expect(screen.getByTestId("interval")).toHaveTextContent("most likely 2–9");
    expect(screen.getByTestId("preview-recorded-only")).toHaveTextContent("severity of F1");
  });

  it("needs valid changes, but no name", async () => {
    let errors = [{ loc: ["name"], msg: "String should have at least 1 character" }];
    open({ "POST /scenarios/validate": () => ({ valid: false, errors, problems: [] }) });
    expect(await screen.findByTestId("validation-errors")).toBeVisible();
    expect(await button()).toBeEnabled();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    errors = [{ loc: ["body"], msg: "must state its rationing case" }];
    await closeRoad();
    await waitFor(async () => {
      expect(await button()).toBeDisabled();
    });
  });

  it("is not shown to viewers", async () => {
    open(
      {
        "GET /scenarios/s1": () => ({
          id: "s1",
          name: "Shared",
          visibility: "shared",
          owner: "someone",
          can_edit: false,
          latest_version: 1,
          problems: [],
          latest_run: null,
          current: {
            name: "Shared",
            description: "",
            body: {},
            data_version: { id: 1, version: "1.0.0" },
          },
        }),
      },
      {
        path: "/scenarios/s1",
        route: "/scenarios/:scenarioId",
        session: { user: { ...SESSION.user, role: "viewer" } as Session["user"] },
      },
    );
    expect(await screen.findByText(/^Read only:/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Preview" })).toBeNull();
  });
});
