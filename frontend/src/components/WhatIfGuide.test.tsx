import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithSession, stubApi } from "../test/utils";
import { WhatIfGuide } from "./WhatIfGuide";

const AS_IS = [0.32, 0.327, 0.353];

/** The three rows of one answer: the probabilities of a Low, Medium and High gap. */
function answer(
  cause: string,
  state: string,
  probabilities: number[] | null,
  extra: Record<string, unknown> = {},
) {
  return ["Low", "Medium", "High"].map((gap, i) => ({
    group_id: "ALL",
    service_id: "S-SD",
    cause,
    cause_state: state,
    gap_state: gap,
    probability_set: probabilities?.[i] ?? null,
    probability_as_is: AS_IS[i],
    left_out_share: 0,
    not_accurate: false,
    cannot_be_set: null,
    ...extra,
  }));
}

const staff = { service_id: "S-HC", cannot_be_set: "staff_travel", not_accurate: true };
const ROWS = [
  ...answer("capacity_in_reach", "high", [0.5, 0.37, 0.13], { left_out_share: 0.0162 }),
  ...answer("capacity_in_reach", "low", [0.2, 0.291, 0.509]),
  ...answer("capacity_in_reach", "medium", [0.32, 0.327, 0.3529]),
  ...answer("demand", "high", [0.1, 0.283, 0.617], { left_out_share: 0.2953, not_accurate: true }),
  // Access without a car is never medium in these draws.
  ...answer("access_no_car", "low", [0.1, 0.229, 0.671]),
  ...answer("access_no_car", "high", [0.5, 0.327, 0.173]),
  ...answer("access_car", "low", null, staff),
  ...answer("access_no_car", "low", [0.1, 0.267, 0.633], { service_id: "S-HC" }),
];

function show(rows: unknown[], { service = "S-SD", baseline = true } = {}) {
  const api = stubApi({ "GET /runs/r1/tables/gap_what_if": () => rows });
  renderWithSession(
    <WhatIfGuide
      runId="r1"
      group="ALL"
      service={service}
      groupName="All residents"
      serviceName="Social services desk"
      baseline={baseline}
    />,
  );
  return api;
}

/** The text of the cells of the row of a gap state. */
function cells(state: string) {
  return within(screen.getByRole("row", { name: new RegExp(`^${state}`) }))
    .getAllByRole("cell")
    .map((c) => c.textContent);
}

const choose = async (cause: string) =>
  userEvent.selectOptions(await screen.findByRole("combobox", { name: "Cause to change" }), cause);

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("WhatIfGuide (#90)", () => {
  it("shows today's probabilities, and with a cause and a state the stored answer next to them", async () => {
    const { calls } = show(ROWS);
    await choose("Capacity in reach");
    expect(cells("High")).toEqual(["35 %"]);

    await userEvent.click(screen.getByRole("radio", { name: "high" }));
    expect(screen.getByTestId("whatif-sentence")).toHaveTextContent(
      "If capacity in reach were high, the probability of a high service gap would fall from 35 % to about 13 %.",
    );
    expect(cells("Low")).toEqual(["32 %", "50 %"]);
    expect(cells("Medium")).toEqual(["33 %", "37 %"]);
    expect(cells("High")).toEqual(["35 %", "13 %"]);
    // Below the limit there is no mark; the share left out is in the details.
    expect(screen.queryByTestId("whatif-not-accurate")).toBeNull();
    expect(screen.getByText(/Share of the draws left out/)).toHaveTextContent("2 %");

    // Another state changes the numbers at once, from the table already read.
    await userEvent.click(screen.getByRole("radio", { name: "low" }));
    expect(screen.getByTestId("whatif-sentence")).toHaveTextContent(
      "would rise from 35 % to about 51 %",
    );
    await userEvent.click(screen.getByRole("radio", { name: "medium" }));
    expect(screen.getByTestId("whatif-sentence")).toHaveTextContent("would stay at about 35 %");
    expect(calls).toHaveLength(1);
  });

  it("is always marked as a guide, with a link to the scenario editor and no service units", async () => {
    show(ROWS);
    await choose("Capacity in reach");
    await userEvent.click(screen.getByRole("radio", { name: "high" }));
    const panel = screen.getByTestId("what-if");
    expect(within(panel).getByRole("note")).toHaveTextContent("not a result");
    expect(screen.getByRole("link", { name: "Open the scenario editor" })).toHaveAttribute(
      "href",
      "/scenarios/new",
    );
    expect(panel).not.toHaveTextContent(/per week|\d (hours|appointments)/);
  });

  it("does not let a state that was never drawn be chosen, and says why", async () => {
    show(ROWS);
    await choose("Capacity in reach");
    await userEvent.click(screen.getByRole("radio", { name: "medium" }));
    // The chosen state does not exist for the next cause: nothing is chosen there.
    await choose("Access without a car");
    expect(screen.getByRole("radio", { name: "medium" })).toBeDisabled();
    expect(screen.getByRole("radio", { name: "medium" })).not.toBeChecked();
    expect(screen.getByTestId("whatif-unseen")).toHaveTextContent(
      "Cannot be chosen: medium. It never appeared in the model's draws.",
    );
    expect(screen.queryByTestId("whatif-sentence")).toBeNull();
    expect(screen.getByRole("radio", { name: "low" })).toBeEnabled();
  });

  it("puts an answer that is not accurate in a closed section, with its share", async () => {
    show(ROWS);
    await choose("Estimated demand");
    await userEvent.click(screen.getByRole("radio", { name: "high" }));
    const marked = screen.getByTestId("whatif-not-accurate");
    expect(marked).toHaveTextContent("This answer is not accurate: 30 % of it");
    expect(marked).toHaveTextContent("never appeared in the model's draws");
    expect(screen.getByTestId("whatif-sentence")).not.toBeVisible();
    await userEvent.click(screen.getByText("Show the answer, for checking only"));
    expect(screen.getByTestId("whatif-sentence")).toBeVisible();
    expect(cells("High")).toEqual(["35 %", "62 %"]);
  });

  it("gives a message instead of a probability for access with a car where the staff travel", async () => {
    show(ROWS, { service: "S-HC" });
    await choose("Access with a car");
    expect(screen.getByTestId("whatif-cannot")).toHaveTextContent(
      "Access with a car cannot be set alone here",
    );
    expect(screen.queryByRole("radio")).toBeNull();
    expect(screen.queryByTestId("whatif-table")).toBeNull();

    await choose("Access without a car");
    expect(screen.getByText(/changes access with and without a car together/)).toBeVisible();
    await userEvent.click(screen.getByRole("radio", { name: "low" }));
    expect(cells("High")).toEqual(["35 %", "63 %"]);
  });

  it("names the scenario instead of today on a scenario run", async () => {
    show(ROWS, { baseline: false });
    expect(await screen.findByRole("columnheader", { name: "With the scenario" })).toBeVisible();
    expect(screen.queryByRole("columnheader", { name: "Today" })).toBeNull();
  });

  it("says that a run without the table has no guide, without an error", async () => {
    show([]);
    expect(await screen.findByText(/This run has no what-if guide/)).toBeVisible();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("reads in Greek", async () => {
    localStorage.setItem("sn-lang", "el");
    show(ROWS);
    await userEvent.selectOptions(
      await screen.findByRole("combobox", { name: "Αιτία που αλλάζει" }),
      "Δυναμικότητα σε απόσταση πρόσβασης",
    );
    await userEvent.click(screen.getByRole("radio", { name: "υψηλή" }));
    expect(screen.getByTestId("whatif-sentence")).toHaveTextContent(
      "Αν η δυναμικότητα σε απόσταση πρόσβασης ήταν υψηλή, η πιθανότητα υψηλού κενού εξυπηρέτησης θα έπεφτε από 35 % σε περίπου 13 %.",
    );
  });
});
