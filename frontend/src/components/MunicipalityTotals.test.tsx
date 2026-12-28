import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { jsonResponse, renderWithSession, stubApi } from "../test/utils";
import { MunicipalityTotals } from "./MunicipalityTotals";

const WEEKLY = "service units per week";

function indicator(id: string, unit: string, additive: boolean) {
  return { id, label: id, unit, deterministic: false, group_dependent: true, additive };
}

const RUN = {
  id: "r1",
  is_baseline: true,
  indicators: [
    indicator("estimated_demand", WEEKLY, true),
    indicator("supply", WEEKLY, true),
    indicator("service_gap", WEEKLY, true),
    indicator("service_gap_ratio", "share", false),
  ],
};

function total(id: string, values: [number, number, number] | null, extra = {}) {
  const [median, low, high] = values ?? [null, null, null];
  return {
    indicator: id,
    group_id: "ALL",
    service_id: "S1",
    time_label: "static",
    mean: median,
    median,
    low,
    high,
    n_samples: values ? 1000 : null,
    units: 6,
    missing_units: [],
    ...extra,
  };
}

const TOTALS = [
  total("estimated_demand", [163.434, 72.027, 341.671]),
  total("supply", [132.711, 102.895, 163.145]),
  total("service_gap", [27.64, 0, 211.39]),
  total("service_gap", [3, 0, 18], { group_id: "G1" }),
  total("service_gap", [999, 998, 1000], { service_id: "S2" }),
];

function show(answer: unknown, { run = RUN, group = "ALL", groupName = "All residents" } = {}) {
  const stub = stubApi({ "GET /runs/r1/totals": () => answer });
  renderWithSession(
    <MunicipalityTotals
      run={run}
      context={{
        indicator: "supply",
        group,
        groupName,
        service: "S1",
        serviceName: "Home care",
        serviceUnit: "hour",
        travels: "staff",
      }}
      interval="90 % interval"
      unitNames={{ U1: "Unit U1" }}
    />,
  );
  return stub;
}

describe("totals of the municipality (#83)", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("shows each total of the chosen group and service with its own range", async () => {
    show(TOTALS);
    const table = await screen.findByTestId("totals-table");
    expect(table).toHaveTextContent("Most likely value and range (90 % interval)");
    expect(within(table).getByRole("row", { name: /^Estimated demand/ })).toHaveTextContent(
      "163.43 hours per week (most likely 72.03–341.67)",
    );
    expect(within(table).getByRole("row", { name: /^Supply/ })).toHaveTextContent(
      "132.71 hours per week (most likely 102.9–163.15)",
    );
    expect(within(table).getByRole("row", { name: /^Service gap/ })).toHaveTextContent(
      "27.64 hours per week (most likely 0–211.39)",
    );
    // A share has no total, and another service is never added or shown.
    expect(table).not.toHaveTextContent("ratio");
    expect(table).not.toHaveTextContent("999");
    const panel = screen.getByTestId("municipality-totals");
    expect(panel).toHaveTextContent("It is not the sum of their ranges.");
    expect(panel).toHaveTextContent("Supply left over in one spatial unit does not cover");
  });

  it("shows each total also without the scenario, with the difference (#43)", async () => {
    show(
      [
        total("supply", [140, 110, 170], {
          baseline: 132.71,
          baseline_low: 102.9,
          baseline_high: 163.15,
          difference: 7.4,
          difference_low: 5.1,
          difference_high: 9.8,
          changed_share: 1,
          difference_kind: "draws",
        }),
      ],
      { run: { ...RUN, is_baseline: false } },
    );
    const table = await screen.findByTestId("totals-table");
    const line = within(table).getByRole("row", { name: /^Supply/ });
    expect(line).toHaveTextContent("132.71 hours per week (most likely 102.9–163.15)");
    expect(line).toHaveTextContent("+7.4 hours per week (most likely between +5.1 and +9.8)");
    expect(within(table).getByRole("columnheader", { name: "Without the scenario" })).toBeVisible();
  });

  it("says the service gap of the whole municipality in words", async () => {
    show(TOTALS);
    expect(await screen.findByTestId("meaning")).toHaveTextContent(
      "In a typical week, about 28 hours for “Home care” that the residents of the municipality would ask for are not covered by the facilities whose staff can reach them.",
    );
    expect(screen.getByTestId("meaning")).toHaveTextContent(
      "These are hours for the whole municipality, not per person.",
    );
  });

  it("reads the totals of a group, not of all residents", async () => {
    show(TOTALS, { group: "G1", groupName: "Older people" });
    const table = await screen.findByTestId("totals-table");
    expect(table).toHaveTextContent("3 hours per week (most likely 0–18)");
    expect(within(table).getByRole("row", { name: /^Supply/ })).toHaveTextContent("not available");
    expect(screen.getByTestId("meaning")).toHaveTextContent(
      "the residents of the municipality in the group “Older people”",
    );
  });

  it("names the spatial units without a value instead of giving a partial total", async () => {
    show([total("service_gap", null, { units: 5, missing_units: ["U1"] })]);
    expect(await screen.findByTestId("totals-missing")).toHaveTextContent(
      "these spatial units have no value: Unit U1.",
    );
    expect(screen.getByRole("row", { name: /^Service gap/ })).toHaveTextContent("not available");
    expect(screen.queryByTestId("meaning")).not.toBeInTheDocument();
  });

  it("says when the group and service have no totals", async () => {
    show([]);
    expect(
      await screen.findByText("There are no totals for this group and service."),
    ).toBeVisible();
  });

  it("says what to do for a run made before totals were stored", async () => {
    const detail =
      "this run was made before municipality totals were stored; start it again to get them";
    show(jsonResponse({ detail }, 409));
    expect(await screen.findByText(detail)).toBeVisible();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows a failure as an error", async () => {
    show(jsonResponse({ detail: "boom" }, 500));
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
  });

  it("says that the values are those with the scenario", async () => {
    show(TOTALS, { run: { ...RUN, is_baseline: false } });
    expect(await screen.findByTestId("totals-table")).toHaveTextContent("With the scenario:");
  });

  it("shows nothing, and asks for nothing, when no indicator can be added", () => {
    const run = { ...RUN, indicators: RUN.indicators.filter((i) => !i.additive) };
    const { calls } = show(TOTALS, { run });
    expect(screen.queryByTestId("municipality-totals")).not.toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it("reads in Greek", async () => {
    window.localStorage.setItem("sn-lang", "el");
    show(TOTALS);
    expect(await screen.findByRole("heading", { name: "Σύνολα του δήμου" })).toBeVisible();
    expect(screen.getByTestId("meaning")).toHaveTextContent(
      "περίπου 28 ώρες για «Home care» που θα ζητούσαν οι κάτοικοι του δήμου δεν καλύπτονται από τις δομές με προσωπικό που μπορεί να πάει σε αυτούς.",
    );
    expect(screen.getByTestId("meaning")).toHaveTextContent("Είναι ώρες για όλο τον δήμο");
  });
});
