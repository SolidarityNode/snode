import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { jsonResponse, renderWithSession, stubApi } from "../test/utils";
import { CAUSES, CAUSE_STATES, type Cause, type CauseState } from "./causes";
import { GapExplanation } from "./GapExplanation";

const ADVERSE: Record<Cause, CauseState> = {
  demand: "high",
  access_no_car: "low",
  access_car: "low",
  capacity_in_reach: "low",
};

/** The 12 rows of one gap state of a unit; `shares` gives [unit, unit_all, area, area_all]. */
function explanation(
  unit: string,
  gapState: string,
  share: number,
  shares: Record<string, number[]> = {},
) {
  return CAUSES.flatMap((cause) =>
    CAUSE_STATES.map((state) => {
      const [u, all, area, areaAll] = shares[`${cause}.${state}`] ?? [0.1, 0.2, 0.3, 0.4];
      return {
        unit_id: unit,
        group_id: "ALL",
        service_id: "S-SD",
        gap_state: gapState,
        gap_state_share: share,
        area_gap_state_share: 0.353,
        cause,
        cause_state: state,
        adverse: ADVERSE[cause] === state,
        unit: u,
        unit_all: all,
        area,
        area_all: areaAll,
      };
    }),
  );
}

/** The four rows of `gap_statements` of a unit, out of order as the database may return them. */
function statements(
  unit: string,
  high: number,
  standing: Partial<Record<Cause, number>> = {},
  depends: [Cause, number] | null = null,
) {
  return [...CAUSES].reverse().map((cause) => ({
    unit_id: unit,
    group_id: "ALL",
    service_id: "S-SD",
    draws: 1000,
    high_draws: high,
    cause,
    adverse_share: standing[cause] ?? 0.4,
    standing_difficulty: standing[cause] !== undefined,
    separation: high === 0 || high === 1000 ? null : depends?.[0] === cause ? depends[1] : 3,
    depends_on: depends?.[0] === cause,
  }));
}

const A4 = {
  gap_explanations: [
    ...explanation("A4", "Medium", 0.198),
    ...explanation("A4", "High", 0.802, {
      "access_no_car.low": [1, 1, 0.633, 0.333],
      "demand.high": [0.078, 0.063, 0.5, 0.333],
      "demand.low": [0.004, 0.9996, 0, 1],
    }),
    ...explanation("A5", "High", 0.202),
  ],
  gap_statements: [
    ...statements("A4", 802, { access_no_car: 1, access_car: 0.996, capacity_in_reach: 0.96 }, [
      "demand",
      34.552508,
    ]),
    ...statements("A5", 202),
  ],
};

function show(
  tables: { gap_explanations: unknown[]; gap_statements: unknown[] },
  unit = "A4",
  staffTravel = false,
) {
  stubApi({
    "GET /runs/r1/tables/gap_explanations": () => tables.gap_explanations,
    "GET /runs/r1/tables/gap_statements": () => tables.gap_statements,
  });
  renderWithSession(
    <GapExplanation
      runId="r1"
      unit={unit}
      group="ALL"
      service="S-SD"
      supply="3 appointments per week (most likely 0–6)"
      staffTravel={staffTravel}
    />,
  );
  return screen.findByTestId("gap-explanation");
}

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("GapExplanation (#90)", () => {
  it("names the standing difficulties and what a high gap depends on, with their shares", async () => {
    const section = await show(A4);
    expect(
      await within(section).findByText(
        "The service gap is high in 80 % of the draws of this spatial unit, and in 35 % of the draws of the whole area. Its supply is 3 appointments per week (most likely 0–6).",
      ),
    ).toBeVisible();
    // Access before capacity in reach, whatever the order of the rows.
    expect(
      within(within(section).getByTestId("why-standing"))
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual([
      "low access without a car, in 100 % of the draws",
      "low access with a car, in >99 % of the draws",
      "low capacity in reach, in 96 % of the draws",
    ]);
    const depends = within(section).getByTestId("why-depends");
    expect(depends).toHaveTextContent(
      "Whether the service gap is high depends mostly on how large the demand really is.",
    );
    expect(depends).toHaveTextContent("by 35 points");
    expect(section).not.toHaveTextContent("None of the four causes");
    expect(section).not.toHaveTextContent(/gap rises/);
  });

  it("shows the shares of the unit's high draws next to all its draws and the area", async () => {
    await show(A4);
    const table = await screen.findByTestId("why-shares");
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(2 + 12);
    const cells = (row: HTMLElement | undefined) =>
      row
        ? within(row)
            .getAllByRole("cell")
            .map((c) => c.textContent)
        : [];
    const access = rows.find((r) => r.textContent.startsWith("Access without a car"));
    expect(access).toHaveTextContent("low (unfavourable)");
    expect(cells(access)).toEqual(["100 %", "100 %", "63 %", "33 %"]);
    // A share that is not 0 or 1 never reads as "0 %" or "100 %".
    expect(cells(rows[2])).toEqual(["<1 %", ">99 %", "0 %", "100 %"]);
    expect(cells(rows[4])).toEqual(["8 %", "6 %", "50 %", "33 %"]);
  });

  it("says that no cause stands out when neither statement holds", async () => {
    const section = await show(A4, "A5");
    expect(
      await within(section).findByText("None of the four causes stands out here."),
    ).toBeVisible();
    expect(within(section).queryByTestId("why-standing")).toBeNull();
    expect(within(section).queryByTestId("why-depends")).toBeNull();
  });

  it("makes no statement on what a gap that is high in every draw depends on", async () => {
    const section = await show({
      gap_explanations: explanation("A4", "High", 1),
      gap_statements: statements("A4", 1000, { access_no_car: 1 }),
    });
    expect(await within(section).findByText(/high in every draw/)).toBeVisible();
    expect(within(section).queryByTestId("why-depends")).toBeNull();
    expect(section).toHaveTextContent("low access without a car, in 100 % of the draws");
  });

  it("has no shares and no statement about a high gap for a unit without high draws", async () => {
    const section = await show({
      gap_explanations: explanation("A4", "Low", 1),
      gap_statements: statements("A4", 0, { demand: 0.93 }),
    });
    expect(await within(section).findByText(/not high in any draw/)).toBeVisible();
    expect(section).toHaveTextContent("many requests, in 93 % of the draws");
    expect(section).not.toHaveTextContent("None of the four causes");
    expect(within(section).queryByTestId("why-shares")).toBeNull();
  });

  it("speaks of the staff's access where the staff travel", async () => {
    const section = await show(
      {
        gap_explanations: explanation("A4", "High", 0.5),
        gap_statements: statements("A4", 500, {}, ["access_no_car", 30]),
      },
      "A4",
      true,
    );
    expect(await within(section).findByTestId("why-depends")).toHaveTextContent(
      "how easily the staff really reach the residents",
    );
    expect(section).toHaveTextContent("access is the same with and without a car");
  });

  it("says that a run without the tables has no explanation, without an error", async () => {
    const section = await show({ gap_explanations: [], gap_statements: [] });
    expect(
      await within(section).findByText(/This run has no explanation of the service gap/),
    ).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says so for a unit without estimated demand", async () => {
    const section = await show(A4, "A9");
    expect(await within(section).findByText(/no estimated demand/)).toBeVisible();
  });

  it("says how likely a high service gap is without the scenario (#43)", async () => {
    stubApi({
      "GET /runs/r1/tables/gap_explanations": () => A4.gap_explanations,
      "GET /runs/r1/tables/gap_statements": () => A4.gap_statements,
      "GET /runs/r1/tables/effect_shares": () =>
        ["Low", "High"].map((state) => ({
          unit_id: "A4",
          group_id: "ALL",
          service_id: "S-SD",
          indicator: "service_gap_state",
          state,
          share: state === "High" ? 0.8 : 0.2,
          without: state === "High" ? 0.75 : 0.25,
          difference: state === "High" ? 0.05 : -0.05,
        })),
    });
    renderWithSession(
      <GapExplanation
        runId="r1"
        unit="A4"
        group="ALL"
        service="S-SD"
        supply="3"
        staffTravel={false}
        withScenario
      />,
    );
    expect(await screen.findByTestId("why-high-effect")).toHaveTextContent(
      "Without the scenario it would be high in 75 % of the draws of this spatial unit: +5 % of the draws (worse).",
    );
  });

  it("shows an error when the tables cannot be read, not a missing explanation", async () => {
    const failed = () => jsonResponse({ detail: "broken" }, 500);
    stubApi({
      "GET /runs/r1/tables/gap_explanations": failed,
      "GET /runs/r1/tables/gap_statements": failed,
    });
    renderWithSession(
      <GapExplanation
        runId="r1"
        unit="A4"
        group="ALL"
        service="S-SD"
        supply="3"
        staffTravel={false}
      />,
    );
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(screen.queryByText(/This run has no explanation/)).toBeNull();
  });

  it("reads in Greek", async () => {
    localStorage.setItem("sn-lang", "el");
    const section = await show(A4);
    expect(await within(section).findByTestId("why-depends")).toHaveTextContent(
      "Το αν το κενό εξυπηρέτησης είναι υψηλό εξαρτάται κυρίως από το πόσο μεγάλη είναι πραγματικά η ζήτηση.",
    );
    expect(section).toHaveTextContent("χαμηλή πρόσβαση χωρίς αυτοκίνητο, στο 100 % των κληρώσεων");
  });
});
