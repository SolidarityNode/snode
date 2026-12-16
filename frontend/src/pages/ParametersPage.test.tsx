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
    families: ["fixed", "lognormal", "pert", "triangular"],
    share: false,
    unit: "minutes",
  },
  {
    code: "car_access_share",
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

function stub(s = state()) {
  return stubApi({
    "GET /parameter-set": () => s,
    "GET /data-versions/1/catalog": () => CATALOG,
    "POST /parameter-set/describe": () => ({ median: 20, low: 16.9, high: 23.2 }),
    "POST /parameter-set/overrides": () => ({
      override_set: 1,
      version: "demo-study-area-a 1.0.0+local.1",
    }),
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
});
