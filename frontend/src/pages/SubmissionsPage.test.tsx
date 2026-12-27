import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { PROPOSALS } from "../test/proposals";
import { renderWithSession, stubApi } from "../test/utils";
import { Layout } from "../components/Layout";
import { HubLinkPanel } from "./HubLinkPanel";
import { SubmissionPage, SubmissionsPage } from "./SubmissionsPage";

const ADMIN = {
  id: 1,
  name: "admin",
  email: "admin@example.invalid",
  role: "admin" as const,
  active: true,
  language: null,
};
const VIEWER = {
  id: 3,
  name: "viewer",
  email: "viewer@example.invalid",
  role: "viewer" as const,
  active: true,
  language: null,
};
const SYNC = {
  configured: true,
  sync_enabled: true,
  last_sync_at: "2026-11-26T10:00:00Z",
  last_contact_at: "2026-11-26T10:00:00Z",
  last_error: null,
};

const SUMMARY = {
  id: "11111111-1111-4111-8111-111111111111",
  municipality_id: "M-A",
  kind: "import" as const,
  status: "rejected" as const,
  file_name: "fix.csv",
  comment: "",
  complete_list: false,
  created_at: "2026-11-26T09:00:00Z",
  sent_at: "2026-11-26T09:01:00Z",
  offline: false,
  last_error: null,
  next_attempt_at: null,
  hub_comment: "Phone number is wrong",
  published_in: null,
  imported_in: null,
  withdraw_requested: false,
  summary: { add: 0, update: 1, close: 0 },
  errors: 0,
  created_by: 1,
  created_by_name: "analyst",
};

const SUBMISSION = {
  ...SUMMARY,
  status: "imported" as const,
  hub_comment: null,
  published_in: "1.1.0",
  imported_in: "1.1.0",
  base_package_version: "1.0.0",
  is_correction: false,
  report: {
    entries: [
      {
        severity: "warning",
        code: "hub.import.personal_column",
        message: "column contact_person looks like personal data and was dropped",
        params: { column: "contact_person" },
        row: null,
        column: "contact_person",
      },
    ],
  },
  items: [
    {
      item_no: 1,
      action: "update",
      facility_id: "F-1",
      label: "Centre",
      rows: [2],
      before: { name: "Old" },
      after: { name: "New" },
      fields: ["name"],
    },
  ],
  attempts: 1,
  hub_changeset_id: 9,
  hub_decided_at: "2026-11-26T11:00:00Z",
  hub_conflicts: [{ facility_id: "F-1", resolution: "hub" }],
  submitted_by: "u-0a1b2c3d",
  events: [
    {
      from_status: null,
      to_status: "draft",
      by_user: "u-0a1b2c3d",
      by_hub: null,
      at: "2026-11-26T09:00:00Z",
      note: "",
    },
    {
      from_status: "pending_review",
      to_status: "approved",
      by_user: null,
      by_hub: "hubadmin",
      at: "2026-11-26T11:00:00Z",
      note: "",
    },
  ],
};

describe("municipal submissions", () => {
  it("lists submissions with status, the hub's comment and the last check", async () => {
    const { calls } = stubApi({
      "GET /submissions": () => [SUMMARY],
      "GET /submissions/sync": () => SYNC,
      "POST /submissions/sync": () => ({ queued: true }),
    });
    renderWithSession(<SubmissionsPage />);
    const list = await screen.findByTestId("submission-list");
    const row = await within(list).findByRole("row", { name: /fix\.csv/ });
    expect(row).toHaveTextContent("rejected");
    expect(row).toHaveTextContent("Phone number is wrong");
    expect(screen.getByTestId("sync-state")).toHaveTextContent("Last check with the hub");
    await userEvent.click(screen.getByRole("button", { name: "Check now" }));
    expect(calls.some((c) => c.method === "POST" && c.path === "/submissions/sync")).toBe(true);
  });

  it("shows a submission of parameter values next to the package's (#122)", async () => {
    const parameters = {
      ...SUBMISSION,
      municipality_id: null,
      kind: "parameters" as const,
      status: "approved" as const,
      file_name: null,
      published_in: null,
      imported_in: null,
      summary: null,
      override_set: 4,
      parameter_rows: 1,
      report: { entries: [], errors: 0 },
      items: [],
      proposals: PROPOSALS,
      hub_conflicts: [{ facility_id: null, row_no: 1, fields: [], resolution: "municipality" }],
    };
    stubApi({
      "GET /submissions": () => [parameters],
      "GET /submissions/sync": () => SYNC,
      [`GET /submissions/${SUBMISSION.id}`]: () => parameters,
    });
    const list = renderWithSession(<SubmissionsPage />);
    const row = await screen.findByRole("row", { name: /parameter values: 1/ });
    expect(row).toHaveTextContent("whole study area");
    expect(row).toHaveTextContent("version 4 of the changes");
    list.unmount();
    renderWithSession(<SubmissionPage />, {
      path: `/submissions/${SUBMISSION.id}`,
      route: "/submissions/:submissionId",
    });
    const table = await screen.findByTestId("proposals");
    expect(table).toHaveTextContent("Older people, walking");
    expect(table).toHaveTextContent("30 min (most likely 23.8 min–36.2 min)");
    expect(table).toHaveTextContent("15 min (most likely 11.9 min–18.1 min)");
    expect(table).toHaveTextContent("Walking survey");
    expect(screen.getByTestId("conflict-resolution")).toHaveTextContent(
      "apply the municipality's change",
    );
    expect(screen.queryByTestId("validation-report")).toBeNull();
    expect(screen.queryByTestId("nothing-to-send")).toBeNull();
  });

  it("shows viewers nothing: no page and no navigation entry", async () => {
    const { calls } = stubApi({});
    renderWithSession(<SubmissionsPage />, { session: { user: VIEWER } });
    expect(screen.getByText("Submissions are made by analysts and administrators.")).toBeVisible();
    renderWithSession(<Layout />, { session: { user: VIEWER } });
    expect(screen.queryByRole("link", { name: "Submissions" })).toBeNull();
    await waitFor(() => {
      expect(calls.filter((c) => c.path.startsWith("/submissions"))).toHaveLength(0);
    });
  });

  it("shows the local report, the history and how the hub resolved each conflict", async () => {
    stubApi({ [`GET /submissions/${SUBMISSION.id}`]: () => SUBMISSION });
    renderWithSession(<SubmissionPage />, {
      path: `/submissions/${SUBMISSION.id}`,
      route: "/submissions/:submissionId",
    });
    expect(await screen.findByTestId("submission-status")).toHaveTextContent("imported");
    expect(screen.getByTestId("submission-status")).toHaveTextContent("u-0a1b2c3d");
    expect(screen.getByTestId("validation-report")).toHaveTextContent("contact_person");
    expect(screen.getByTestId("conflict-resolution")).toHaveTextContent("keep the hub's value");
    expect(screen.getByTestId("submission-history")).toHaveTextContent("hub (hubadmin)");
    expect(screen.queryByRole("button", { name: "Withdraw" })).toBeNull();
  });

  it("offers Export instead of Send when sync with the hub is switched off", async () => {
    const draft = { ...SUBMISSION, status: "draft" as const, hub_changeset_id: null, events: [] };
    stubApi({
      [`GET /submissions/${SUBMISSION.id}`]: () => draft,
      "GET /submissions/sync": () => ({ ...SYNC, sync_enabled: false }),
    });
    renderWithSession(<SubmissionPage />, {
      session: { user: ADMIN },
      path: `/submissions/${SUBMISSION.id}`,
      route: "/submissions/:submissionId",
    });
    expect(await screen.findByTestId("sync-off")).toHaveTextContent("switched off");
    expect(screen.queryByRole("button", { name: "Send to the hub" })).toBeNull();
    expect(screen.getByRole("link", { name: "Export submission file" })).toBeVisible();
  });

  it("does not offer Withdraw once the hub refused a withdrawal", async () => {
    const pending = {
      ...SUBMISSION,
      status: "pending_review" as const,
      withdraw_refused: true,
    };
    stubApi({
      [`GET /submissions/${SUBMISSION.id}`]: () => pending,
      "GET /submissions/sync": () => SYNC,
    });
    renderWithSession(<SubmissionPage />, {
      session: { user: ADMIN },
      path: `/submissions/${SUBMISSION.id}`,
      route: "/submissions/:submissionId",
    });
    expect(await screen.findByTestId("submission-status")).toHaveTextContent("pending review");
    expect(screen.queryByRole("button", { name: "Withdraw" })).toBeNull();
  });
});

describe("submission page details (UAT 02)", () => {
  it("shows no conflict once the submission is withdrawn", async () => {
    const withdrawn = {
      ...SUBMISSION,
      status: "withdrawn" as const,
      hub_conflicts: [{ facility_id: "F-1", resolution: null }],
    };
    stubApi({
      [`GET /submissions/${SUBMISSION.id}`]: () => withdrawn,
      "GET /submissions/sync": () => SYNC,
    });
    renderWithSession(<SubmissionPage />, {
      session: { user: ADMIN },
      path: `/submissions/${SUBMISSION.id}`,
      route: "/submissions/:submissionId",
    });
    expect(await screen.findByTestId("submission-status")).toHaveTextContent("withdrawn");
    expect(screen.queryByTestId("conflict-resolution")).toBeNull();
  });

  it("says why there is no Send when nothing would change", async () => {
    const empty = {
      ...SUBMISSION,
      status: "draft" as const,
      hub_changeset_id: null,
      items: [],
      summary: { add: 0, update: 0, close: 0 },
      events: [],
    };
    stubApi({
      [`GET /submissions/${SUBMISSION.id}`]: () => empty,
      "GET /submissions/sync": () => SYNC,
    });
    renderWithSession(<SubmissionPage />, {
      session: { user: ADMIN },
      path: `/submissions/${SUBMISSION.id}`,
      route: "/submissions/:submissionId",
    });
    expect(await screen.findByTestId("nothing-to-send")).toHaveTextContent("nothing to send");
    expect(screen.queryByRole("button", { name: "Send to the hub" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Export submission file" })).toBeNull();
  });

  it("puts the technical reason of an unreachable hub under Technical details", async () => {
    stubApi({
      "GET /submissions": () => [],
      "GET /submissions/sync": () => ({
        ...SYNC,
        last_error: "the hub could not be reached: [Errno -2] Name or service not known",
      }),
    });
    renderWithSession(<SubmissionsPage />, { session: { user: ADMIN } });
    const state = await screen.findByTestId("sync-state");
    await waitFor(() => {
      expect(state).toHaveTextContent("The hub could not be reached. Try again later.");
    });
    const details = within(state).getByText("Technical details").closest("details");
    expect(details).not.toHaveAttribute("open");
    expect(details).toHaveTextContent("[Errno -2] Name or service not known");
  });
});

describe("hub connection panel", () => {
  it("shows the connection without the token and downloads a new version into the preview", async () => {
    let polled = 0;
    const link = {
      configured: true,
      hub_url: "http://sn-hub:8080",
      token_present: true,
      sync_enabled: true,
      sync_seconds: 300,
      installation_id: "22222222-2222-4222-8222-222222222222",
      installation_name: "Study area A",
      study_area_id: "study-area-a",
      last_sync_at: "2026-11-26T10:00:00Z",
      last_contact_at: "2026-11-26T10:00:00Z",
      last_error: null,
      packages: [],
      active_version: "1.0.0",
      new_versions: [{ version: "1.1.0", changes: "1 facility updated" }],
      downloads: [],
    };
    const download = {
      id: "33333333-3333-4333-8333-333333333333",
      version: "1.1.0",
      status: "queued",
      staging_id: null,
      error: null,
      requested_at: "2026-11-26T12:00:00Z",
      requested_by: "admin",
    };
    const previews: unknown[] = [];
    stubApi({
      "GET /hub-link": () => link,
      "POST /hub-link/downloads": () => download,
      [`GET /hub-link/downloads/${download.id}`]: () =>
        ++polled > 1 ? { ...download, status: "done", staging_id: "s1" } : download,
      [`GET /hub-link/downloads/${download.id}/preview`]: () => ({ source: "hub", problems: [] }),
    });
    renderWithSession(<HubLinkPanel onPreview={(p) => previews.push(p)} />, {
      session: { user: ADMIN },
    });
    expect(await screen.findByTestId("hub-link-token")).toHaveTextContent("yes");
    expect(screen.getByTestId("hub-link")).not.toHaveTextContent("sn_inst_");
    expect(screen.getByTestId("new-version")).toHaveTextContent("New version available.");
    await userEvent.click(screen.getByRole("button", { name: "Download" }));
    await waitFor(
      () => {
        expect(previews).toHaveLength(1);
      },
      { timeout: 5000 },
    );
  });
});
