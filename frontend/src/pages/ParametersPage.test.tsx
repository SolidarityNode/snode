import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderWithSession, stubApi } from "../test/utils";
import { ParametersPage } from "./ParametersPage";

const T0 = {
  parameter: "t0",
  group_id: "G-OLD",
  service_id: "",
  mode: "walk",
  component: "",
  area_id: "",
  facility_id: "",
  family: "pert",
  low: "15",
  most_likely: "20",
  high: "30",
  alpha: "",
  beta: "",
  median: "",
  gsd: "",
  value: "",
  unit: "minutes",
  source: "Synthetic demo",
  source_level: "",
  note: "placeholder",
};
const SHARE = {
  ...T0,
  parameter: "car_access_share",
  mode: "",
  family: "beta",
  low: "",
  most_likely: "",
  high: "",
  alpha: "140",
  beta: "260",
  unit: "share",
};
const PARAMETERS = [
  {
    code: "t0",
    required: ["mode"],
    optional: ["group_id", "service_id"],
    families: ["fixed", "lognormal", "pert", "triangular"],
    share: false,
    unit: "minutes",
  },
  {
    code: "car_access_share",
    required: ["group_id"],
    optional: ["area_id"],
    families: ["beta", "fixed", "pert", "triangular"],
    share: true,
    unit: "share",
  },
];

function state(extra: Record<string, unknown> = {}) {
  return {
    data_version_id: 1,
    package_id: "demo-study-area-a",
    package_version: "1.0.0",
    version: "demo-study-area-a 1.0.0+local.0",
    sha256: "a".repeat(64),
    override_set: 0,
    can_edit: true,
    values: [
      {
        parameter: "t0",
        key: { group_id: "G-OLD", mode: "walk" },
        effective: T0,
        package: T0,
        overridden: false,
        median: 20.6,
        low: 17.2,
        high: 25.1,
      },
      {
        parameter: "car_access_share",
        key: { group_id: "G-OLD" },
        effective: SHARE,
        package: SHARE,
        overridden: false,
        median: 0.35,
        low: 0.311,
        high: 0.389,
      },
    ],
    services: [],
    overrides: [],
    sets: [],
    reconcile: [],
    parameters: PARAMETERS,
    ...extra,
  };
}
const CATALOG = {
  groups: [{ group_id: "G-OLD", name: "Older people" }],
  services: [{ service_id: "S-SD", name: "Social services desk" }],
};

const UNITS = {
  type: "FeatureCollection",
  features: ["A1", "A4"].map((id) => ({
    type: "Feature",
    id,
    properties: { unit_id: id, name: `Unit ${id}`, municipality_id: "M-A" },
    geometry: null,
  })),
};
const DESK = {
  service_id: "S-SD",
  who_travels: "residents",
  visit_length_min: "30",
  uses_places: "false",
  uses_staff_hours: "true",
  uses_opening_hours: "true",
};
const DESK_ROW = {
  service_id: "S-SD",
  effective: DESK,
  package: DESK,
  overridden: false,
  local_only: false,
};

const SEARCH_UNSET = { extra_minutes: 0, set_by: null, set_at: null, can_edit: true };

interface SavedBody {
  note: string;
  overrides: { kind: string; row: Record<string, string>; from_operation_data: boolean }[];
}

function stub(s = state(), extra: Parameters<typeof stubApi>[0] = {}) {
  return stubApi({
    "GET /data-versions/1/layers/spatial_units": () => UNITS,
    "GET /parameter-set": () => s,
    "GET /find-service/default": () => SEARCH_UNSET,
    "GET /data-versions/1/catalog": () => CATALOG,
    "POST /parameter-set/describe": () => ({ median: 20, low: 16.9, high: 23.2 }),
    "POST /parameter-set/overrides": () => ({
      override_set: 1,
      version: "demo-study-area-a 1.0.0+local.1",
    }),
    ...extra,
  });
}

function render() {
  renderWithSession(<ParametersPage />, { path: "/parameters", route: "/parameters" });
}

describe("ParametersPage", () => {
  it("shows each value with its range and the package's value in words", async () => {
    stub();
    render();
    expect(await screen.findByTestId("params-version")).toHaveTextContent(
      "Version in use: demo-study-area-a 1.0.0+local.0",
    );
    const t0 = screen.getByRole("row", { name: /time limit of the trip/ });
    expect(t0).toHaveTextContent("Older people, walking");
    expect(t0).toHaveTextContent("20.6 min (most likely 17.2 min–25.1 min)");
    expect(t0).toHaveTextContent("lowest 15 min, most likely 20 min, highest 30 min");
    const share = screen.getByRole("row", { name: /car-access share/ });
    expect(share).toHaveTextContent("35 % (most likely 31.1 %–38.9 %)");
    expect(share).toHaveTextContent("counted: 140 of 400");
  });

  it("says that an expert's range is widened when drawn", async () => {
    const expert = { ...T0, source_level: "expert" };
    stub(
      state({
        values: [
          {
            parameter: "t0",
            key: { group_id: "G-OLD", mode: "walk" },
            effective: expert,
            package: expert,
            overridden: false,
            median: 20.4,
            low: 13.1,
            high: 32.0,
            widened_by: 2.4,
          },
        ],
      }),
    );
    render();
    const row = await screen.findByRole("row", { name: /time limit of the trip/ });
    expect(row).toHaveTextContent("20.4 min (most likely 13.1 min–32 min)");
    expect(within(row).getByTestId("widened")).toHaveTextContent(
      "An expert's range: widened ×2.4 when drawn",
    );
    expect(row).toHaveTextContent("lowest 15 min, most likely 20 min, highest 30 min");
  });

  it("asks how the value is known, never for a distribution, and says the numbers in words", async () => {
    const { calls } = stub();
    render();
    const t0 = await screen.findByRole("row", { name: /time limit of the trip/ });
    await userEvent.click(within(t0).getByRole("button", { name: "Change" }));
    const form = screen.getByTestId("params-form");
    expect(form.textContent).not.toMatch(/pert|beta|lognormal|triangular|distribution/i);
    // T₀ is not a share: no "counted" way; it is measured, so the measured way is offered.
    expect(within(form).queryByLabelText("Counted: how many of how many")).toBeNull();
    expect(
      within(form).getByLabelText("Measured: typical value and how much it varies"),
    ).toBeVisible();
    await userEvent.click(within(form).getByLabelText("Lowest, most likely and highest value"));
    await userEvent.type(within(form).getByLabelText("Lowest"), "15");
    await userEvent.type(within(form).getByLabelText("Most likely"), "20");
    await userEvent.type(within(form).getByLabelText("Highest"), "25");
    expect(
      await within(form).findByText(
        "Most likely about 20 min; 9 times in 10 between 16.9 min and 23.2 min.",
      ),
    ).toBeVisible();
    await userEvent.type(within(form).getByLabelText(/Where the value comes from/), "Local survey");
    await userEvent.click(within(form).getByRole("button", { name: "Save as a new version" }));
    await waitFor(() => {
      expect(calls.some((c) => c.path === "/parameter-set/overrides")).toBe(true);
    });
    const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as {
      overrides: { kind: string; row: Record<string, string> }[];
    };
    expect(body.overrides).toHaveLength(1);
    expect(body.overrides[0]?.row).toMatchObject({
      parameter: "t0",
      group_id: "G-OLD",
      mode: "walk",
      family: "pert",
      low: "15",
      most_likely: "20",
      high: "25",
      source: "Local survey",
    });
  });

  it("takes shares as percentages and counts as how many of how many", async () => {
    const { calls } = stub();
    render();
    const share = await screen.findByRole("row", { name: /car-access share/ });
    await userEvent.click(within(share).getByRole("button", { name: "Change" }));
    const form = screen.getByTestId("params-form");
    expect(within(form).queryByLabelText(/Measured/)).toBeNull(); // no lognormal for shares
    await userEvent.click(within(form).getByLabelText("Counted: how many of how many"));
    await userEvent.type(within(form).getByLabelText("How many"), "150");
    await userEvent.type(within(form).getByLabelText("Of how many"), "400");
    await userEvent.type(within(form).getByLabelText(/Where the value comes from/), "Our survey");
    await userEvent.click(within(form).getByRole("button", { name: "Save as a new version" }));
    await waitFor(() => {
      expect(calls.some((c) => c.path === "/parameter-set/overrides")).toBe(true);
    });
    const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as {
      overrides: { row: Record<string, string> }[];
    };
    expect(body.overrides[0]?.row).toMatchObject({ family: "beta", alpha: "150", beta: "250" });
  });

  it("takes only whole numbers for counts, without separators", async () => {
    const { calls } = stub();
    render();
    const share = await screen.findByRole("row", { name: /car-access share/ });
    await userEvent.click(within(share).getByRole("button", { name: "Change" }));
    const form = screen.getByTestId("params-form");
    await userEvent.click(within(form).getByLabelText("Counted: how many of how many"));
    const count = within(form).getByLabelText("How many");
    const total = within(form).getByLabelText("Of how many");
    await userEvent.type(total, "30000");
    await userEvent.type(within(form).getByLabelText(/Where the value comes from/), "Register");
    for (const typed of ["1,200", "1.200", "1 200", "1.5", "-5"]) {
      await userEvent.clear(count);
      await userEvent.type(count, typed);
      expect(count).toBeInvalid();
      await userEvent.click(within(form).getByRole("button", { name: "Save as a new version" }));
    }
    expect(calls.some((c) => c.path === "/parameter-set/overrides")).toBe(false);
    await userEvent.clear(count);
    await userEvent.type(count, "1200");
    await userEvent.click(within(form).getByRole("button", { name: "Save as a new version" }));
    expect(await screen.findByText("Saved: demo-study-area-a 1.0.0+local.1.")).toBeVisible();
    const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as SavedBody;
    expect(body.overrides[0]?.row).toMatchObject({ alpha: "1200", beta: "28800" });
  });

  it("removes a change of a service the data no longer have, with its staff's limits", async () => {
    const staff = { ...DESK, service_id: "S-GONE", who_travels: "staff" };
    const limit = { ...T0, parameter: "t0_staff", group_id: "", service_id: "S-GONE" };
    const gone = [
      { kind: "services", row: staff },
      { kind: "values", row: limit },
      { kind: "values", row: { ...limit, mode: "car" } },
    ];
    const { calls } = stub(
      state({
        overrides: [
          { kind: "values", row: T0, from_operation_data: false },
          ...gone.map((o) => ({ ...o, from_operation_data: false })),
        ],
        reconcile: gone.map((o, i) => ({
          ...o,
          row_no: i + 2,
          status: "unresolved",
          package_row: null,
        })),
      }),
    );
    render();
    const box = await screen.findByTestId("params-reconcile");
    const [first] = within(box).getAllByRole("button", { name: "Remove my change" });
    await userEvent.click(first as HTMLElement);
    expect(await screen.findByText("Saved: demo-study-area-a 1.0.0+local.1.")).toBeVisible();
    const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as SavedBody;
    expect(body.overrides.map((o) => o.row.parameter)).toEqual(["t0"]);
  });

  it("lets a viewer read but not change, and lists overrides to keep after an update", async () => {
    stub(
      state({
        can_edit: false,
        reconcile: [
          {
            row_no: 1,
            kind: "values",
            row: T0,
            status: "changed",
            package_row: { ...T0, most_likely: "22" },
          },
        ],
      }),
    );
    render();
    const reconcile = await screen.findByTestId("params-reconcile");
    expect(reconcile).toHaveTextContent(
      "time limit of the trip (T₀) (Older people, walking): the package value changed after you changed it.",
    );
    expect(reconcile).toHaveTextContent("Package now: lowest 15 min, most likely 22 min");
    expect(screen.queryByRole("button", { name: "Change" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove my change" })).toBeNull();
  });

  it("adds a more specific value: the parameter is fixed, the key columns are chosen", async () => {
    const { calls } = stub();
    render();
    const t0 = await screen.findByRole("row", { name: /time limit of the trip/ });
    await userEvent.click(within(t0).getByRole("button", { name: "Add a more specific value" }));
    const form = screen.getByTestId("params-form");
    expect(within(form).getByRole("heading")).toHaveFocus();
    // Only the columns the API gives for T₀; the row it starts from already has a value.
    expect(within(form).queryByLabelText("Municipality or spatial unit")).toBeNull();
    expect(within(form).getByTestId("params-scope")).toHaveTextContent("already has a value");
    expect(within(form).getByRole("button", { name: "Save as a new version" })).toBeDisabled();
    // The mode is required, so it cannot be left open; the group and the service can.
    expect(within(within(form).getByLabelText("Mode")).queryByText(/every/)).toBeNull();
    await userEvent.selectOptions(
      within(form).getByLabelText("Group"),
      "everyone: every group and all residents",
    );
    await userEvent.selectOptions(within(form).getByLabelText("Service"), "Social services desk");
    const scope = within(form).getByTestId("params-scope");
    expect(scope).toHaveTextContent(
      "The new value applies to: everyone: every group and all residents · Social services desk · walking.",
    );
    expect(scope).toHaveTextContent("the most specific one is used");
    await userEvent.type(within(form).getByLabelText("Lowest"), "15");
    await userEvent.type(within(form).getByLabelText("Most likely"), "25");
    await userEvent.type(within(form).getByLabelText("Highest"), "35");
    await userEvent.type(within(form).getByLabelText(/Where the value comes from/), "Local survey");
    await userEvent.click(within(form).getByRole("button", { name: "Save as a new version" }));
    expect(await screen.findByText("Saved: demo-study-area-a 1.0.0+local.1.")).toBeVisible();
    const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as SavedBody;
    expect(body.overrides).toHaveLength(1);
    expect(body.overrides[0]?.row).toMatchObject({
      parameter: "t0",
      group_id: "",
      service_id: "S-SD",
      mode: "walk",
      family: "pert",
      low: "15",
      most_likely: "25",
      high: "35",
    });
  });

  it("offers the municipalities and spatial units for a value of one area", async () => {
    stub();
    render();
    const share = await screen.findByRole("row", { name: /car-access share/ });
    await userEvent.click(within(share).getByRole("button", { name: "Add a more specific value" }));
    const area = screen.getByLabelText("Municipality or spatial unit");
    await within(area).findByRole("option", { name: "Unit A4" });
    expect(within(area).getByRole("option", { name: "Municipality M-A" })).toHaveValue("M-A");
    await userEvent.selectOptions(area, "Unit A4");
    expect(screen.getByTestId("params-scope")).toHaveTextContent("Older people · Unit A4.");
  });

  it("shows an added value next to the package's values of the same kind", async () => {
    const rows = state().values;
    const desk = { ...T0, group_id: "", service_id: "S-SD" };
    const added = {
      ...rows[0],
      key: { service_id: "S-SD", mode: "walk" },
      effective: desk,
      package: null,
      overridden: true,
    };
    stub(state({ values: [...rows, added] }));
    render();
    const table = await screen.findByTestId("params-table");
    const names = within(table)
      .getAllByRole("row")
      .slice(1)
      .map((r) => r.children[1]?.textContent);
    expect(names).toEqual([
      "Older people, walking",
      "Social services desk, walking",
      "Older people",
    ]);
  });

  it("changes a service's configuration in plain words, next to the package's", async () => {
    const { calls } = stub(state({ services: [DESK_ROW] }));
    render();
    const table = await screen.findByTestId("params-services");
    const desk = within(table).getByRole("row", { name: /Social services desk/ });
    expect(desk).toHaveTextContent(
      "the residents go to the facility; a visit lasts 30 min; limited by: staff hours, opening hours",
    );
    await userEvent.click(within(desk).getByRole("button", { name: "Change" }));
    const form = screen.getByTestId("params-service-form");
    expect(within(form).getByLabelText("the residents go to the facility")).toBeChecked();
    const visit = within(form).getByLabelText(/How long is a visit/);
    await userEvent.clear(visit);
    await userEvent.type(visit, "45");
    await userEvent.type(within(form).getByLabelText(/Where the change comes from/), "Desk diary");
    await userEvent.click(within(form).getByRole("button", { name: "Save as a new version" }));
    expect(await screen.findByText("Saved: demo-study-area-a 1.0.0+local.1.")).toBeVisible();
    const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as SavedBody;
    expect(body.note).toBe("Social services desk: Desk diary");
    expect(body.overrides).toEqual([
      {
        kind: "services",
        row: { ...DESK, visit_length_min: "45" },
        from_operation_data: false,
        source: "Desk diary",
      },
    ]);
  });

  it("asks for the staff's time limits with the staff's trip, and says what is missing", async () => {
    const { calls } = stub(state({ services: [DESK_ROW] }), {
      "POST /parameter-set/overrides": () =>
        new Response(
          JSON.stringify({
            detail: {
              message: "the override set has problems; nothing was saved",
              problems: [
                "override row 1: staff travel needs a t0_staff row for S-SD and mode walk " +
                  "(the staff use the fastest mode)",
              ],
            },
          }),
          { status: 422, headers: { "Content-Type": "application/json" } },
        ),
    });
    render();
    const table = await screen.findByTestId("params-services");
    await userEvent.click(within(table).getByRole("button", { name: "Change" }));
    const form = screen.getByTestId("params-service-form");
    await userEvent.click(within(form).getByLabelText("the staff go to the residents"));
    const car = within(form).getByRole("group", { name: /staff's trip \(T₀\), car/ });
    await userEvent.type(within(car).getByLabelText("Lowest"), "20");
    await userEvent.type(within(car).getByLabelText("Most likely"), "30");
    await userEvent.type(within(car).getByLabelText("Highest"), "40");
    await userEvent.type(within(form).getByLabelText(/Where the change comes from/), "Rota");
    await userEvent.click(within(form).getByRole("button", { name: "Save as a new version" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(
      "Configuration of Social services desk: when the staff go to the residents, Social " +
        "services desk needs a time limit of the staff's trip (T₀) for: walking.",
    );
    const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as SavedBody;
    expect(body.overrides.map((o) => [o.kind, o.row.parameter, o.row.mode])).toEqual([
      ["services", undefined, undefined],
      ["values", "t0_staff", "car"],
    ]);
  });

  it("undoes a service's change with the staff's time limits that came with it", async () => {
    const staff = { ...DESK, who_travels: "staff" };
    const limit = { ...T0, parameter: "t0_staff", group_id: "", service_id: "S-SD" };
    const { calls } = stub(
      state({
        services: [{ ...DESK_ROW, effective: staff, overridden: true }],
        overrides: [
          { kind: "values", row: T0, from_operation_data: false },
          { kind: "values", row: limit, from_operation_data: false },
          { kind: "services", row: staff, from_operation_data: false },
        ],
      }),
    );
    render();
    const table = await screen.findByTestId("params-services");
    expect(table).toHaveTextContent("local change");
    await userEvent.click(within(table).getByRole("button", { name: "Undo my change" }));
    expect(await screen.findByText("Saved: demo-study-area-a 1.0.0+local.1.")).toBeVisible();
    const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as SavedBody;
    expect(body.overrides.map((o) => o.row.parameter)).toEqual(["t0"]);
  });

  it("says why undoing a change is refused", async () => {
    const rows = state().values;
    const limit = { ...T0, parameter: "t0_staff", group_id: "", service_id: "S-SD" };
    stub(
      state({
        values: [
          ...rows,
          {
            ...rows[0],
            parameter: "t0_staff",
            key: { service_id: "S-SD", mode: "walk" },
            effective: limit,
            package: null,
            overridden: true,
          },
        ],
        overrides: [
          { kind: "values", row: limit, from_operation_data: false },
          {
            kind: "services",
            row: { ...DESK, who_travels: "staff" },
            from_operation_data: false,
          },
        ],
      }),
      {
        "POST /parameter-set/overrides": () =>
          new Response(
            JSON.stringify({
              detail: {
                message: "the override set has problems; nothing was saved",
                problems: [
                  "override row 1: staff travel needs a t0_staff row for S-SD and mode walk " +
                    "(the staff use the fastest mode)",
                ],
              },
            }),
            { status: 422, headers: { "Content-Type": "application/json" } },
          ),
      },
    );
    render();
    await userEvent.click(await screen.findByRole("button", { name: "Undo my change" }));
    expect(await screen.findByTestId("params-problems")).toHaveTextContent(
      "Nothing was saved:Configuration of Social services desk: when the staff go",
    );
  });

  it("sets the default of the service search apart from the parameter set", async () => {
    const { calls } = stub(state(), {
      "PUT /find-service/default": () => ({
        extra_minutes: 10,
        set_by: "analyst",
        set_at: "2026-12-26T10:00:00Z",
        can_edit: true,
      }),
    });
    render();
    const part = within(await screen.findByRole("region", { name: "Service search" }));
    expect(await part.findByTestId("service-search-current")).toHaveTextContent(
      "Default in use: 0 min. Not set yet, so the nearest facility is suggested.",
    );
    const field = part.getByLabelText("Default minutes to go further");
    const save = part.getByRole("button", { name: "Save the default" });
    expect(save).toBeDisabled();
    await userEvent.clear(field);
    await userEvent.type(field, "2.5");
    expect(save).toBeDisabled(); // whole minutes only
    await userEvent.clear(field);
    await userEvent.type(field, "10");
    await userEvent.click(save);
    expect(await part.findByText("The default was saved.")).toBeInTheDocument();
    expect(part.getByTestId("service-search-current")).toHaveTextContent(
      /Default in use: 10 min\. Set by analyst, /,
    );
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ extra_minutes: 10 });
    expect(calls.some((c) => c.path === "/parameter-set/overrides")).toBe(false);
    expect(screen.getByTestId("params-version")).toHaveTextContent("+local.0");
  });

  it("shows a viewer the default of the service search without a way to change it", async () => {
    stub(state({ can_edit: false }), {
      "GET /find-service/default": () => ({ ...SEARCH_UNSET, extra_minutes: 10, can_edit: false }),
    });
    render();
    const part = within(await screen.findByRole("region", { name: "Service search" }));
    expect(await part.findByTestId("service-search-current")).toHaveTextContent("10 min");
    expect(part.queryByRole("spinbutton")).toBeNull();
    expect(part.queryByRole("button")).toBeNull();
  });

  describe("and the hub (#122)", () => {
    const LOCAL = { ...T0, source: "Request log" };
    const marked = state({
      values: [{ ...state().values[0], effective: LOCAL, overridden: true, local_only: true }],
      overrides: [{ kind: "values", row: LOCAL, from_operation_data: true }],
      sets: [
        {
          version: 2,
          created_at: "2026-12-27T10:00:00Z",
          created_by: "analyst",
          note: "",
          rows: 1,
          local_only: 1,
          submission: null,
        },
        {
          version: 1,
          created_at: "2026-12-27T09:00:00Z",
          created_by: "analyst",
          note: "",
          rows: 1,
          local_only: 0,
          submission: { id: "s-1", status: "published", published_in: "1.1.0" },
        },
      ],
    });

    it("shows which values are local only and the status of each submission", async () => {
      stub(marked);
      render();
      const row = await screen.findByRole("row", { name: /time limit of the trip/ });
      expect(within(row).getByTestId("local-only")).toHaveTextContent("local only");
      const [second, first] = within(screen.getByTestId("params-history")).getAllByRole("listitem");
      expect(second).toHaveTextContent("1 value(s) from operation data, local only");
      expect(within(second as HTMLElement).queryByRole("link")).toBeNull();
      expect(first).toHaveTextContent("published (published in 1.1.0)");
      expect(within(first as HTMLElement).getByRole("link")).toHaveAttribute(
        "href",
        "/submissions/s-1",
      );
    });

    it("keeps the mark of a value from operation data when it is changed", async () => {
      const { calls } = stub(marked);
      render();
      const row = await screen.findByRole("row", { name: /time limit of the trip/ });
      await userEvent.click(within(row).getByRole("button", { name: "Change" }));
      const form = screen.getByTestId("params-form");
      expect(within(form).getByLabelText("Computed from our own operation data")).toBeChecked();
      expect(within(form).getByTestId("params-hub-note")).toHaveTextContent(
        "it is not sent to the hub",
      );
      await userEvent.click(within(form).getByLabelText("I know the exact value"));
      await userEvent.type(within(form).getByLabelText("Value"), "18");
      await userEvent.type(
        within(form).getByLabelText(/Where the value comes from/),
        "Request log",
      );
      await userEvent.click(within(form).getByRole("button", { name: "Save as a new version" }));
      expect(await screen.findByText("Nothing is sent to the hub.")).toBeVisible();
      const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as SavedBody;
      expect(body.overrides.map((o) => o.from_operation_data)).toEqual([true]);
    });

    it("marks a service's setting as computed from operation data", async () => {
      const { calls } = stub(state({ services: [DESK_ROW] }));
      render();
      const table = await screen.findByTestId("params-services");
      await userEvent.click(within(table).getByRole("button", { name: "Change" }));
      const form = screen.getByTestId("params-service-form");
      expect(within(form).getByTestId("params-hub-note")).toHaveTextContent("proposed to the hub");
      await userEvent.click(within(form).getByLabelText("Computed from our own operation data"));
      await userEvent.type(within(form).getByLabelText(/Where the change comes from/), "Log");
      await userEvent.click(within(form).getByRole("button", { name: "Save as a new version" }));
      await waitFor(() => {
        const body = calls.find((c) => c.path === "/parameter-set/overrides")?.body as SavedBody;
        expect(body.overrides.map((o) => o.from_operation_data)).toEqual([true]);
      });
    });

    it("links to the submission after saving", async () => {
      stub(marked, {
        "POST /parameter-set/overrides": () => ({
          override_set: 3,
          version: "demo-study-area-a 1.0.0+local.3",
          submission: { id: "s-3", status: "sent", published_in: null },
        }),
      });
      render();
      const row = await screen.findByRole("row", { name: /time limit of the trip/ });
      await userEvent.click(within(row).getByRole("button", { name: "Undo my change" }));
      expect(await screen.findByText(/on its way to the hub as a proposal/)).toBeVisible();
      expect(screen.getByRole("link", { name: "See the submission" })).toHaveAttribute(
        "href",
        "/submissions/s-3",
      );
    });

    it("says that the package now has the installation's value", async () => {
      const reconcile = [
        { row_no: 1, kind: "values", row: T0, status: "matches", package_row: T0 },
      ];
      stub(state({ reconcile }));
      render();
      expect(await screen.findByTestId("params-reconcile")).toHaveTextContent(
        "the package now has your value as its default",
      );
    });
  });
});
