import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { renderWithSession, stubApi } from "../../test/utils";
import { HubChangesetPage } from "./HubFacilitiesPage";
import { HubEdgesPage } from "./HubEdgesPage";

const E13 = {
  edge_id: "E13",
  municipality_id: "M-A",
  quality: "open_data",
  from_node_id: "N-A4",
  to_node_id: "N-A5",
  length_m: 5000,
  steps: false,
  travel_time_walk_min: 14.399999999999999,
  travel_time_walk_tf_min: 60,
  travel_time_car_min: 10,
  travel_time_car_tf_min: 10,
  closable: false,
  corrected_fields: [],
  geometry: {
    type: "LineString",
    coordinates: [
      [23.1, 38.1],
      [23.2, 38.1],
    ],
  },
};
const E14 = {
  ...E13,
  edge_id: "E14",
  from_node_id: "N-F2",
  to_node_id: "N-A6",
  steps: true,
  travel_time_car_min: null,
  travel_time_car_tf_min: null,
};
const CHECK = {
  id: 6,
  kind: "network_check",
  municipality_id: "M-A",
  study_area_id: null,
  status: "succeeded",
  processing_note: "DP-003",
  inputs: [],
  parameters: {},
  outputs: {},
  checks: [
    {
      code: "hub.base.unit_no_return",
      severity: "warning",
      message:
        "spatial unit A4, car: from its node N-A4 the main network can be reached, but the way back is missing (check one-way edges)",
      params: {},
    },
  ],
  affected_municipalities: [],
  changed: false,
  summary: "connectivity check of M-A after a correction: 1 warning(s)",
  created_at: "2026-12-27T10:00:00Z",
  finished_at: "2026-12-27T10:00:01Z",
  job: null,
};
const PROPOSED = {
  id: 3,
  kind: "edge",
  municipality_id: "M-A",
  status: "pending",
  source: "manual edit",
  comment: "",
  file_name: null,
  complete_list: false,
  is_correction: true,
  created_at: "2026-12-27T10:00:00Z",
  decided_at: null,
  created_by_name: "analyst",
  decided_by_name: null,
  summary: { add: 0, update: 1, close: 0 },
  errors: 0,
  licence: "ODbL-1.0",
  attribution: "Manual edit in the hub",
  file_sha256: null,
  decision_comment: "",
  record_id: null,
  report: { entries: [] },
  items: [
    {
      item_no: 1,
      action: "update",
      facility_id: null,
      edge_id: "E13",
      label: "N-A4 → N-A5",
      rows: [],
      before: { ...E13 },
      after: { ...E13, travel_time_car_tf_min: null, closable: true },
      fields: ["travel_time_car_tf_min", "closable"],
    },
  ],
};
const route = { path: "/onboarding/M-A/edges", route: "/onboarding/:municipalityId/edges" };

afterEach(() => {
  localStorage.removeItem("sn-lang");
});

describe("road network of a municipality in the hub", () => {
  it("proposes a one-way correction and shows the difference in words", async () => {
    let sent: unknown = null;
    stubApi({
      "GET /hub/edges": () => [E13, E14],
      "GET /hub/edges/E13/history": () => [],
      "POST /hub/edges/edits": (_url, init) => {
        sent = JSON.parse(init.body ?? "{}");
        return PROPOSED;
      },
    });
    renderWithSession(<HubEdgesPage />, route);
    await userEvent.click(await screen.findByRole("button", { name: "E13" }));
    const form = screen.getByRole("form", { name: "Correct edge E13" });
    const car = within(form).getByRole("group", { name: "By car" });
    expect(within(car).getByLabelText("Minutes from N-A5 to N-A4")).toHaveValue(10);
    await userEvent.selectOptions(
      within(car).getByLabelText("Direction"),
      "one-way, from N-A4 to N-A5",
    );
    // The closed direction has no minutes to fill in.
    expect(within(car).queryByLabelText("Minutes from N-A5 to N-A4")).toBeNull();
    const walk = within(form).getByRole("group", { name: "On foot" });
    expect(within(walk).getByLabelText("Minutes from N-A4 to N-A5")).toHaveValue(14.4);
    await userEvent.click(within(form).getByLabelText("A scenario may close it"));
    await userEvent.type(within(form).getByLabelText("Comment"), "one-way sign");
    await userEvent.click(within(form).getByRole("button", { name: "Create the changeset" }));
    await waitFor(() => {
      // Untouched minutes go back exactly as they are stored, not as they are shown.
      expect(sent).toEqual({
        edge_id: "E13",
        modes: {
          walk: { direction: "both", from_to_min: 14.399999999999999, to_from_min: 60 },
          car: { direction: "forward", from_to_min: 10, to_from_min: null },
        },
        closable: true,
        comment: "one-way sign",
      });
    });
    const preview = await screen.findByTestId("changeset-preview");
    expect(preview).toHaveTextContent("car, from N-A5 to N-A4: 10 min → not passable");
    expect(preview).toHaveTextContent("Can be closed: no → yes");
    expect(within(preview).getByRole("link", { name: "E13" })).toHaveAttribute(
      "href",
      "/onboarding/M-A/edges?edge=E13",
    );
    expect(screen.getByText(/Waiting for an administrator/)).toBeInTheDocument();
  });

  it("says that a changeset without new values confirms the correction", async () => {
    const item = { ...PROPOSED.items[0], fields: [], after: { ...E13 } };
    const message =
      "edge E13: no value changes; approving confirms the correction after the source changed";
    const entry = { code: "hub.edge.confirms", severity: "info", message, params: { id: "E13" } };
    stubApi({
      "GET /hub/edges": () => [E13],
      "GET /hub/edges/E13/history": () => [],
      "POST /hub/edges/edits": () => ({ ...PROPOSED, items: [item], report: { entries: [entry] } }),
    });
    renderWithSession(<HubEdgesPage />, { ...route, path: "/onboarding/M-A/edges?edge=E13" });
    await userEvent.click(await screen.findByRole("button", { name: "Create the changeset" }));
    expect(await screen.findByTestId("changeset-preview")).toHaveTextContent("no value changes");
    expect(screen.getByTestId("validation-report")).toHaveTextContent(
      "Approving confirms the correction after the source changed.",
    );
  });

  it("shows the new values in the form after an approval", async () => {
    let approved = false;
    stubApi({
      "GET /hub/edges": async () => {
        // The new values arrive later than the decision.
        if (approved) await new Promise((resolve) => setTimeout(resolve, 50));
        return [approved ? { ...E13, travel_time_car_tf_min: null } : E13];
      },
      "GET /hub/edges/E13/history": () => [],
      "POST /hub/edges/edits": () => PROPOSED,
      "POST /hub/changesets/3/approve": () => {
        approved = true;
        return { ...PROPOSED, status: "approved", decided_by_name: "admin" };
      },
    });
    renderWithSession(<HubEdgesPage />, {
      ...route,
      path: "/onboarding/M-A/edges?edge=E13",
      session: {
        user: {
          id: 1,
          name: "admin",
          email: "a@example.invalid",
          role: "admin",
          active: true,
          language: null,
        },
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Create the changeset" }));
    await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
    await waitFor(() => {
      const car = screen.getByRole("group", { name: "By car" });
      expect(within(car).getByLabelText("Direction")).toHaveDisplayValue(
        "one-way, from N-A4 to N-A5",
      );
    });
  });

  it("finds an edge by a node, and shows a mode that does not use it", async () => {
    stubApi({
      "GET /hub/edges": () => [E13, E14],
      "GET /hub/edges/E14/history": () => [
        { ...PROPOSED, changeset_id: 8, action: "update", fields: [], decided_by_name: "admin" },
      ],
    });
    renderWithSession(<HubEdgesPage />, route);
    const list = await screen.findByTestId("edge-list");
    fireEvent.change(screen.getByLabelText(/Find by code/), { target: { value: "n-f2" } });
    expect(within(list).queryByRole("button", { name: "E13" })).toBeNull();
    expect(screen.getByText("Showing 1 of 1")).toBeInTheDocument();
    await userEvent.click(within(list).getByRole("button", { name: "E14" }));
    const car = screen.getByRole("group", { name: "By car" });
    expect(within(car).getByLabelText("Direction")).toHaveDisplayValue("not usable");
    expect(await screen.findByTestId("edge-history")).toHaveTextContent(
      "Corrected in changeset 8, by analyst, approved by admin",
    );
  });

  it("gives viewers the values without a form", async () => {
    stubApi({ "GET /hub/edges": () => [E14], "GET /hub/edges/E14/history": () => [] });
    renderWithSession(<HubEdgesPage />, {
      ...route,
      path: "/onboarding/M-A/edges?edge=E14",
      session: {
        user: {
          id: 2,
          name: "viewer",
          email: "v@example.invalid",
          role: "viewer",
          active: true,
          language: null,
        },
      },
    });
    const panel = await screen.findByTestId("edge-panel");
    expect(panel).toHaveTextContent("walking: 14.4 / 60");
    expect(panel).toHaveTextContent("car: — / —");
    expect(screen.queryByRole("form")).toBeNull();
  });

  it("is translated to Greek, with a decimal comma", async () => {
    localStorage.setItem("sn-lang", "el");
    stubApi({ "GET /hub/edges": () => [E13], "GET /hub/edges/E13/history": () => [] });
    renderWithSession(<HubEdgesPage />, { ...route, path: "/onboarding/M-A/edges?edge=E13" });
    expect(await screen.findByText("Οδικό δίκτυο του δήμου M-A")).toBeInTheDocument();
    expect(await screen.findByTestId("edge-list")).toHaveTextContent("14,4 / 60");
    expect(screen.getAllByText("μονόδρομος, από N-A4 προς N-A5")).toHaveLength(2);
  });
});

describe("an approved correction of an edge", () => {
  it("shows the progress of the connectivity check, then its warnings", async () => {
    const job = {
      id: "00000000-0000-0000-0000-000000000001",
      kind: "hub_network_check",
      status: "queued",
      progress: 0,
      error: null,
      cancel_requested: false,
    };
    const running = { ...CHECK, status: "running", checks: [], summary: "", job };
    stubApi({
      "GET /hub/changesets/3": () => ({
        ...PROPOSED,
        status: "approved",
        decided_by_name: "admin",
        network_check: running,
      }),
      "GET /hub/jobs/.*": () => ({ ...job, status: "succeeded", progress: 100 }),
      "GET /hub/records/6": () => CHECK,
    });
    renderWithSession(<HubChangesetPage />, {
      path: "/changesets/3",
      route: "/changesets/:changesetId",
    });
    const check = await screen.findByTestId("network-check");
    await waitFor(() => {
      expect(check).toHaveTextContent("Connectivity check of M-A after a correction: 1 warning(s)");
    });
    expect(check).toHaveTextContent(
      "Spatial unit A4, car: from its node N-A4 the main network can be reached, but the way back is missing",
    );
  });
});
