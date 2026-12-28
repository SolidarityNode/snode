import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { PROPOSALS } from "../../test/proposals";
import { renderWithSession, stubApi } from "../../test/utils";
import { Layout } from "../../components/Layout";
import { ChangesetView } from "./ChangesetView";
import { HubCoveragePage } from "./HubCoveragePage";
import { HubInstallationsPage } from "./HubInstallationsPage";
import { HubChangesetPage } from "./HubFacilitiesPage";
import { useState } from "react";
import { HubParameterSubmissionPage } from "./HubParameterSubmissionPage";
import { HubStudyAreasPage } from "./HubStudyAreasPage";

const HUB_CONFIG = {
  deployment_mode: "hub" as const,
  basemap: "blank" as const,
  app_env: "test",
  version: "0.1.0",
  git_commit: "abc",
  diagnostic_label: "Diagnostic model: not a research result",
  model_id: "diagnostic-v0",
  model_version: "0.3.2",
  model_diagnostic: true,
  scenario_model_id: "diagnostic-v0",
  scenario_model_version: "0.3.2",
  scenario_model_diagnostic: true,
  docs_url: "https://solidaritynode.github.io/snode/dev/",
};
const ADMIN = {
  id: 1,
  name: "admin",
  email: "admin@example.invalid",
  role: "admin" as const,
  active: true,
  language: null,
};
const cell = (status: string, version = "-") => ({ status, version, updated_at: null });

function row(id: string, status: string, facilities: string) {
  return {
    municipality_id: id,
    name: `Municipality ${id}`,
    status,
    onboarded: status !== "not_started",
    layers: {
      boundaries: cell(status === "not_started" ? "missing" : "open_data", "2026-11"),
      spatial_units: cell("open_data", "2026-11"),
      population: cell("open_data", "2026-11"),
      network: cell("open_data", "2026-11"),
      facilities: cell(facilities, "changeset 1"),
      transit: cell("missing"),
      susceptibility: cell("missing"),
    },
  };
}

describe("hub coverage matrix", () => {
  it("shows every municipality and layer with its status, and filters onboarded ones", async () => {
    let requests = 0;
    const { calls } = stubApi({
      "GET /hub/coverage": () =>
        ++requests > 1
          ? [row("M-A", "facilities_in_progress", "verified_by_municipality")]
          : [
              row("M-A", "facilities_in_progress", "verified_by_municipality"),
              row("M-D", "not_started", "missing"),
            ],
    });
    renderWithSession(<HubCoveragePage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    const table = await screen.findByRole("table", { name: "Municipalities × layers" });
    const a = within(table).getByRole("row", { name: /M-A/ });
    expect(within(a).getByText("verified by the municipality")).toBeInTheDocument();
    expect(within(a).getAllByText("missing")).toHaveLength(2); // transit, susceptibility
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    await userEvent.selectOptions(screen.getByLabelText("Show"), "onboarded");
    await waitFor(() => {
      expect(within(table).getAllByRole("row")).toHaveLength(2);
    });
    expect(within(table).getByRole("row", { name: /M-A/ })).toHaveTextContent("changeset 1");
    expect(calls.filter((c) => c.path === "/hub/coverage")).toHaveLength(2);
  });
});

const CHANGESET = {
  id: 7,
  kind: "import" as const,
  municipality_id: "M-A",
  status: "pending" as const,
  source: "Register",
  comment: "",
  file_name: "only-f1.csv",
  complete_list: true,
  is_correction: false,
  created_at: "2026-11-26T10:00:00Z",
  decided_at: null,
  created_by_name: "analyst",
  decided_by_name: null,
  summary: { add: 0, update: 1, close: 2 },
  errors: 0,
  licence: "CC-BY-4.0",
  attribution: "Register",
  file_sha256: "a".repeat(64),
  offline: false,
  decision_comment: "",
  record_id: null,
  report: {
    entries: [
      {
        code: "hub.import.personal_column",
        severity: "warning",
        message:
          "column contact_person looks like personal data and was dropped (facilities are organisations, not people)",
        params: { column: "contact_person" },
      },
    ],
  },
  items: [
    {
      item_no: 1,
      action: "update" as const,
      facility_id: "HF-000001",
      label: "Community centre 1",
      rows: [2, 3],
      before: { services: { "S-SD": { throughput: 100 } } },
      after: { services: { "S-SD": { throughput: 90 } } },
      fields: ["services.S-SD.throughput"],
    },
    {
      item_no: 2,
      action: "close" as const,
      facility_id: "HF-000002",
      label: "Desk 2",
      rows: [],
      before: {},
      after: null,
      fields: [],
    },
  ],
};

describe("changeset preview", () => {
  it("shows the translated report and the field-level diff, and asks for the closure count", async () => {
    let approved: unknown = null;
    stubApi({
      "POST /hub/changesets/7/approve": (_url, init) => {
        approved = JSON.parse(init.body ?? "{}");
        return { ...CHANGESET, status: "approved", decided_by_name: "admin" };
      },
    });
    renderWithSession(<ChangesetView changeset={CHANGESET} onChange={() => undefined} />, {
      session: { config: HUB_CONFIG, user: ADMIN },
    });
    expect(screen.getByTestId("validation-report")).toHaveTextContent(
      "Column contact_person looks like personal data and was dropped",
    );
    const preview = screen.getByTestId("changeset-preview");
    expect(preview).toHaveTextContent("services.S-SD.throughput: 100 → 90");
    expect(preview).toHaveTextContent("closed (kept with an end date, never deleted)");
    await userEvent.type(
      screen.getByLabelText(/Type 2 to confirm that 2 facilities of M-A will be closed/),
      "2",
    );
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(approved).toEqual({ comment: "", confirm_close: 2, resolutions: {} });
  });

  it("is shown in Greek with the server texts translated", () => {
    localStorage.setItem("sn-lang", "el");
    stubApi({});
    renderWithSession(<ChangesetView changeset={CHANGESET} onChange={() => undefined} />, {
      session: { config: HUB_CONFIG, user: ADMIN },
    });
    expect(screen.getByTestId("validation-report")).toHaveTextContent(
      "Η στήλη contact_person μοιάζει με προσωπικά δεδομένα και αφαιρέθηκε",
    );
    expect(screen.getByRole("button", { name: "Έγκριση" })).toBeInTheDocument();
    localStorage.removeItem("sn-lang");
  });
});

describe("submission review", () => {
  it("shows the source and the conflict, and approves only after each conflict is resolved", async () => {
    let approved: unknown = null;
    const submission = {
      ...CHANGESET,
      id: 9,
      kind: "submission" as const,
      complete_list: false,
      source: "hub.submission.source",
      offline: true,
      base_package_version: "1.0.0",
      items: [
        {
          item_no: 1,
          action: "update" as const,
          facility_id: "HF-000001",
          label: "Community centre 1",
          rows: [2],
          before: { name: "Hub name" },
          after: { name: "Municipal name" },
          fields: ["name"],
          conflict: {
            fields: ["name"],
            municipality: { name: "Old name" },
            hub: { name: "Hub name" },
            proposed: { name: "Municipal name" },
          },
          resolution: null,
        },
      ],
    };
    const { calls } = stubApi({
      "GET /hub/changesets/9": () => submission,
      "POST /hub/changesets/9/review": () => ({
        ...submission,
        review_started_at: "2026-11-29T12:00:00Z",
        review_started_by_name: "admin",
      }),
      "POST /hub/changesets/9/approve": (_url, init) => {
        approved = JSON.parse(init.body ?? "{}");
        return { ...submission, status: "approved" };
      },
    });
    // Opening the page to read it does not start the review.
    const page = renderWithSession(<HubChangesetPage />, {
      path: "/changesets/9",
      route: "/changesets/:changesetId",
      session: { config: HUB_CONFIG, user: ADMIN },
    });
    expect(await screen.findByTestId("start-review")).toHaveTextContent("can still withdraw it");
    expect(calls.filter((c) => c.path === "/hub/changesets/9/review")).toHaveLength(0);
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    page.unmount();
    function Stateful() {
      const [cs, setCs] = useState<typeof submission>(submission);
      return (
        <ChangesetView
          changeset={cs}
          onChange={(next) => {
            setCs(next as typeof submission);
          }}
        />
      );
    }
    renderWithSession(<Stateful />, { session: { config: HUB_CONFIG, user: ADMIN } });
    await userEvent.click(screen.getByRole("button", { name: "Start review" }));
    expect(await screen.findByTestId("review-started")).toHaveTextContent(
      "Review started by admin",
    );
    expect(screen.getByTestId("changeset-source")).toHaveTextContent("offline file");
    expect(screen.getByTestId("changeset-source")).toHaveTextContent("based on package 1.0.0");
    const box = screen.getByTestId("conflict");
    expect(box).toHaveTextContent("Old name");
    expect(box).toHaveTextContent("Hub name");
    expect(box).toHaveTextContent("Municipal name");
    const approve = screen.getByRole("button", { name: "Approve" });
    expect(approve).toBeDisabled();
    await userEvent.click(within(box).getByLabelText("keep the hub's value"));
    expect(approve).toBeEnabled();
    await userEvent.click(approve);
    expect(approved).toEqual({ comment: "", confirm_close: null, resolutions: { "1": "hub" } });
  });
});

describe("review of parameter values (#122)", () => {
  const SUBMISSION = {
    id: 5,
    kind: "parameters" as const,
    study_area_id: "study-area-a",
    installation_name: "Installation A",
    status: "pending" as const,
    row_count: 1,
    created_at: "2026-12-27T10:00:00Z",
    submission_uuid: "11111111-1111-4111-8111-111111111111",
    base_package_version: "1.0.0",
    comment: "",
    submitted_by: "u-0a1b2c3d",
    submitter_role: "analyst",
    offline: false,
    review_started_at: null as string | null,
    review_started_by_name: null as string | null,
    decided_at: null,
    decided_by_name: null,
    decision_comment: "",
    adopted_version: null,
    proposals: PROPOSALS,
  };
  const started = {
    ...SUBMISSION,
    review_started_at: "2026-12-27T11:00:00Z",
    review_started_by_name: "admin",
  };
  const open = (user = ADMIN) =>
    renderWithSession(<HubParameterSubmissionPage />, {
      path: "/parameter-submissions/5",
      route: "/parameter-submissions/:submissionId",
      session: { config: HUB_CONFIG, user },
    });

  it("shows both values with their intervals and adopts after Start review", async () => {
    const { calls } = stubApi({
      "GET /hub/parameter-submissions/5": () => SUBMISSION,
      "POST /hub/parameter-submissions/5/review": () => started,
      "POST /hub/parameter-submissions/5/approve": () => ({
        ...started,
        status: "approved",
        decided_by_name: "admin",
        adopted_version: 2,
      }),
    });
    open();
    const table = await screen.findByTestId("proposals");
    expect(table).toHaveTextContent("30 min (most likely 23.8 min–36.2 min)");
    expect(table).toHaveTextContent("15 min (most likely 11.9 min–18.1 min)");
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Start review" }));
    await userEvent.type(await screen.findByLabelText("Comment"), "thanks");
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByTestId("proposal-adopted")).toHaveTextContent(
      "Adopted in version 2 of the parameter set of study-area-a",
    );
    expect(calls.at(-1)?.body).toEqual({ comment: "thanks", resolutions: {} });
  });

  it("approves only after the conflict is resolved, and not when every value is kept", async () => {
    const [row] = PROPOSALS.rows;
    const conflict = {
      ...started,
      proposals: {
        ...PROPOSALS,
        rows: [
          {
            ...row,
            conflict: true,
            hub_row: { ...row?.package_row, high: "50" },
            hub_range: { median: 31, low: 23, high: 43 },
          },
        ],
      },
    };
    stubApi({ "GET /hub/parameter-submissions/5": () => conflict });
    open();
    const box = await screen.findByTestId("conflict");
    expect(box).toHaveTextContent("31 min (most likely 23 min–43 min)");
    const approve = screen.getByRole("button", { name: "Approve" });
    expect(approve).toBeDisabled();
    await userEvent.click(within(box).getByLabelText("keep the hub's value"));
    expect(approve).toBeDisabled();
    expect(screen.getByText(/there is nothing to approve/)).toBeVisible();
    await userEvent.click(within(box).getByLabelText("apply the municipality's change"));
    expect(approve).toBeEnabled();
  });

  it("lists what was received next to the facility submissions", async () => {
    stubApi({
      "GET /hub/installations": () => [],
      "GET /hub/changesets": () => [],
      "GET /hub/parameter-submissions": () => [SUBMISSION],
    });
    renderWithSession(<HubInstallationsPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    const table = await screen.findByTestId("parameter-submissions");
    expect(within(table).getByRole("link", { name: "5" })).toHaveAttribute(
      "href",
      "/parameter-submissions/5",
    );
    expect(table).toHaveTextContent("Installation A");
    expect(table).toHaveTextContent("pending");
  });
});

describe("withdrawn submission", () => {
  it("shows no conflict box or conflict note, and names the municipality", () => {
    const withdrawn = {
      ...CHANGESET,
      id: 10,
      kind: "submission" as const,
      status: "withdrawn" as const,
      complete_list: false,
      municipality_name: "Municipality A",
      source: "submitted by municipality M-A (installation Inst A, user u-0a1b2c3d, analyst)",
      items: [
        {
          item_no: 1,
          action: "update" as const,
          facility_id: "HF-000001",
          label: "Community centre 1",
          rows: [2],
          before: { name: "Hub name" },
          after: { name: "Municipal name" },
          fields: ["name"],
          conflict: {
            fields: ["name"],
            municipality: { name: "Old name" },
            hub: { name: "Hub name" },
            proposed: { name: "Municipal name" },
          },
          resolution: null,
        },
      ],
    };
    renderWithSession(<ChangesetView changeset={withdrawn} onChange={() => undefined} />, {
      session: { config: HUB_CONFIG, user: ADMIN },
    });
    expect(screen.getByTestId("changeset-preview")).toHaveTextContent("Municipal name");
    expect(screen.queryByTestId("conflict")).toBeNull();
    expect(screen.queryByTestId("conflict-note")).toBeNull();
    expect(screen.getByRole("heading", { level: 3 })).toHaveTextContent("M-A · Municipality A");
    expect(screen.getByTestId("changeset-source")).toHaveTextContent(
      "Submitted by municipality M-A · Municipality A (installation Inst A",
    );
  });
});

describe("installation registry", () => {
  it("registers an installation and shows its token once", async () => {
    const installation = {
      id: "22222222-2222-4222-8222-222222222222",
      name: "Study area A",
      study_area_id: "study-area-a",
      study_area_registered: true,
      active: true,
      token_issued_at: "2026-11-26T10:00:00Z",
      revoked_at: null,
      last_contact_at: null,
      last_contact_address: null,
      created_at: "2026-11-26T10:00:00Z",
    };
    let registered = false;
    stubApi({
      "GET /hub/installations": () => (registered ? [installation] : []),
      "GET /hub/changesets": () => [],
      "POST /hub/installations": () => {
        registered = true;
        return { installation, token: "sn_inst_secret" };
      },
    });
    renderWithSession(<HubInstallationsPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Study area A");
    await userEvent.type(screen.getByRole("textbox", { name: "Study area" }), "study-area-a");
    await userEvent.click(screen.getByRole("button", { name: "Register and issue token" }));
    expect(await screen.findByTestId("token-value")).toHaveTextContent("sn_inst_secret");
    expect(await screen.findByRole("row", { name: /study-area-a/ })).toHaveTextContent("active");
    await userEvent.click(screen.getByRole("button", { name: "I have stored it" }));
    expect(screen.queryByText("sn_inst_secret")).toBeNull();
  });
});

describe("empty lists", () => {
  it("says so when no installation is registered and no submission has arrived", async () => {
    stubApi({
      "GET /hub/installations": () => [],
      "GET /hub/changesets": () => [],
      "GET /hub/parameter-submissions": () => [],
    });
    renderWithSession(<HubInstallationsPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    expect(await screen.findByText("No installation is registered yet.")).toBeInTheDocument();
    expect(screen.getByText("No submission has been received yet.")).toBeInTheDocument();
    expect(screen.getByText("No parameter values have been received yet.")).toBeInTheDocument();
  });
});

describe("study area buffer rule", () => {
  it("shows the travel-time rule with its limit (OQ-28)", async () => {
    stubApi({
      "GET /hub/study-areas": () => [
        {
          id: "study-area-a",
          name: "Study area A",
          core_municipalities: ["M-A"],
          buffer_rule: "travel_time",
          buffer_distance_m: null,
          buffer_time_limit_min: null,
          buffer_limit: {
            limit_min: 45,
            source: "hub_setting",
            parameter_set_version: null,
            fallback: null,
          },
          buffer_municipalities: ["M-B"],
          last_version: null,
          update_available: false,
          pending: {
            last: null,
            features: {},
            coverage: [],
            changed: true,
            changelog: "",
            bump: "initial",
            next_version: "1.0.0",
          },
          packages: [],
        },
      ],
      "GET /hub/coverage": () => [],
      "GET /hub/study-areas/[^/]+/parameter-sets": () => [],
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    expect(
      await screen.findByText(/buffer: M-B \(travel time\) · limit 45 min \(hub setting\)/),
    ).toBeInTheDocument();
    const rule = screen.getByRole("combobox", { name: /Buffer rule/ });
    await userEvent.selectOptions(rule, "travel_time");
    expect(screen.getByLabelText(/Time limit \(minutes/)).toBeInTheDocument();
  });
});

describe("propagation list", () => {
  it("lists study areas with an update available and offers to publish the next version", async () => {
    stubApi({
      "GET /hub/study-areas": () => [
        {
          id: "study-area-a",
          name: "Study area A",
          core_municipalities: ["M-A"],
          buffer_rule: "whole_neighbouring_municipalities",
          buffer_distance_m: null,
          buffer_municipalities: ["M-B", "M-C"],
          last_version: "1.0.0",
          update_available: true,
          pending: {
            last: { version: "1.0.0" },
            features: { facilities: { added: ["HF-000004"], changed: [], closed: [] } },
            coverage: [],
            changed: true,
            changelog:
              "facilities added: HF-000004; Changeset 6 (M-A): 0 added, 1 updated, 0 closed.",
            bump: "minor",
            next_version: "1.1.0",
          },
          packages: [
            {
              id: 1,
              version: "1.0.0",
              status: "published",
              bump: "initial",
              created: "2026-11-26",
              published_at: "2026-11-26T10:00:00Z",
              archive_sha256: "b".repeat(64),
              bytes: 1000,
              error: null,
              job_id: null,
              requested_at: "2026-11-26T10:00:00Z",
              checks: [
                {
                  code: "hub.transit.far",
                  severity: "warning",
                  message:
                    "1 stop(s) farther than 400 m from the walking network left out (the road may be missing from the network data): ST-IND (700 m)",
                  params: { count: 1, limit: 400, stops: "ST-IND (700 m)" },
                },
              ],
            },
          ],
        },
      ],
      "GET /hub/coverage": () => [],
      "GET /hub/study-areas/[^/]+/parameter-sets": () => [],
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    const list = await screen.findByTestId("propagation-list");
    expect(list).toHaveTextContent("study-area-a: 1.0.0 → 1.1.0");
    expect(list).toHaveTextContent("facilities added: HF-000004");
    // One line per change, so translated sentences never run together as ".;".
    const lines = within(screen.getByTestId("draft-changelog-study-area-a")).getAllByRole(
      "listitem",
    );
    expect(lines).toHaveLength(2);
    expect(list).not.toHaveTextContent(".;");
    // Dates in the UI language (en-GB), not the browser's default.
    expect(screen.getByRole("row", { name: /^1\.0\.0/ })).toHaveTextContent("26/11/2026");
    // The build report of a package (#195): stops left out of the public transport.
    await userEvent.click(screen.getByRole("button", { name: "Build report" }));
    expect(screen.getByRole("group", { name: "Build report 1.0.0" })).toHaveTextContent(
      "Stops farther than 400 m from the walking network, left out: 1 (ST-IND (700 m)).",
    );
    expect(screen.getByRole("button", { name: "Publish 1.1.0" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download 1.0.0 (.zip)" })).toHaveAttribute(
      "href",
      "/api/hub/study-areas/study-area-a/packages/1.0.0/download",
    );
  });
});

describe("build report of a package (#407)", () => {
  const pack = (id: number, version: string, unit: string | null) => ({
    id,
    version,
    status: "published",
    bump: "minor",
    created: "2026-11-26",
    published_at: "2026-11-26T10:00:00Z",
    archive_sha256: "b".repeat(64),
    bytes: 1000,
    error: null,
    job_id: null,
    requested_at: "2026-11-26T10:00:00Z",
    checks: unit
      ? [{ code: "test.unit", severity: "warning", message: `Check of ${unit}`, params: {} }]
      : [],
  });

  async function renderPackages() {
    stubApi({
      "GET /hub/study-areas": () => [
        {
          id: "study-area-a",
          name: "Study area A",
          core_municipalities: ["M-A"],
          buffer_rule: "whole_neighbouring_municipalities",
          buffer_distance_m: null,
          buffer_municipalities: [],
          last_version: "1.2.0",
          update_available: false,
          pending: { changed: false, changelog: "", bump: "minor", next_version: "1.3.0" },
          packages: [pack(3, "1.2.0", "A3"), pack(2, "1.1.0", "A2"), pack(1, "1.0.0", null)],
        },
      ],
      "GET /hub/coverage": () => [],
      "GET /hub/study-areas/[^/]+/parameter-sets": () => [],
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    const row = await screen.findByRole("row", { name: /^1\.2\.0/ });
    const button = (version: RegExp) =>
      within(screen.getByRole("row", { name: version })).getByRole("button", {
        name: "Build report",
      });
    return { row, first: button(/^1\.2\.0/), second: button(/^1\.1\.0/) };
  }

  it("opens in a row under its version and closes, with the keyboard", async () => {
    const { row, first } = await renderPackages();
    const user = userEvent.setup();
    const below = row.nextElementSibling;
    expect(first).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Check of A3")).not.toBeInTheDocument();

    while (document.activeElement !== first) await user.tab();
    await user.keyboard("{Enter}");
    expect(first).toHaveFocus();
    expect(first).toHaveAttribute("aria-expanded", "true");
    const report = row.nextElementSibling;
    expect(report).toHaveTextContent("Check of A3");
    expect(report).toHaveAttribute("id", first.getAttribute("aria-controls"));
    // One cell across all the columns.
    expect(report?.querySelector("td")?.colSpan).toBe(row.children.length);
    expect(row).not.toHaveTextContent("Check of A3");

    await user.keyboard("{Enter}");
    expect(first).toHaveFocus();
    expect(first).toHaveAttribute("aria-expanded", "false");
    expect(row.nextElementSibling).toBe(below);
  });

  it("opens the report of its own version, and none for a version without one", async () => {
    const { first, second } = await renderPackages();
    const user = userEvent.setup();
    expect(screen.getAllByRole("button", { name: "Build report" })).toHaveLength(2);

    await user.click(second);
    expect(screen.getByRole("group", { name: "Build report 1.1.0" })).toHaveTextContent(
      "Check of A2",
    );
    expect(screen.queryByText("Check of A3")).not.toBeInTheDocument();
    await user.click(first);
    expect(screen.getByRole("group", { name: "Build report 1.2.0" })).toHaveTextContent(
      "Check of A3",
    );
    await user.click(second);
    expect(screen.queryByText("Check of A2")).not.toBeInTheDocument();
    expect(screen.getByText("Check of A3")).toBeInTheDocument();
  });
});

const FROM_SET = {
  limit_min: 40,
  source: "parameter_set",
  parameter_set_version: 2,
  fallback: null,
};
const PENDING_AREA = {
  id: "study-area-a",
  name: "Study area A",
  core_municipalities: ["M-A"],
  buffer_rule: "travel_time",
  buffer_distance_m: null,
  buffer_time_limit_min: null,
  buffer_limit: FROM_SET,
  buffer_municipalities: ["M-B"],
  last_version: "1.0.0",
  update_available: true,
  pending: {
    last: { version: "1.0.0" },
    features: {},
    coverage: [],
    changed: true,
    changelog: "parameter set version 2",
    bump: "minor",
    next_version: "1.1.0",
    parameters: {
      version: 2,
      previous_version: 1,
      added: [],
      removed: [],
      changed: ["demand_rate group_id=G-OLD service_id=S-HC"],
      source_changed: false,
    },
    parameters_version: 2,
    buffer_limit: FROM_SET,
    buffer_limit_previous_min: 45,
    parameters_left_out: [
      { row: "availability facility_id=F2", missing: [{ column: "facility_id", id: "F2" }] },
    ],
  },
  packages: [],
};
const SUMMARY = { values: 46, services: 2, per_parameter: { demand_rate: 12 }, placeholders: 46 };
const SET_V2 = {
  id: 2,
  version: 2,
  source: { name: "Demo values", version: "1.0", licence: "CC-BY-4.0", attribution: "Demo" },
  sha256: "c".repeat(64),
  comment: "",
  uploaded_at: "2026-12-15T10:00:00Z",
  uploaded_by_name: "admin",
  summary: SUMMARY,
  kept_unmatched: [],
  changes: null,
};

describe("parameter set of a study area (#121)", () => {
  it("shows the version the next package carries, its changes and the rows left out", async () => {
    stubApi({
      "GET /hub/study-areas": () => [PENDING_AREA],
      "GET /hub/coverage": () => [],
      "GET /hub/study-areas/study-area-a/parameter-sets": () => [SET_V2],
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    const panel = await screen.findByTestId("parameter-set-study-area-a");
    expect(await within(panel).findByTestId("parameter-set-latest")).toHaveTextContent(
      "Version 2, source Demo values: 46 values, configuration of 2 services",
    );
    expect(within(panel).getByTestId("parameter-set-pending")).toHaveTextContent(
      "The next package carries version 2 of the parameter set (the last package has version 1)",
    );
    expect(within(panel).getByTestId("parameter-set-pending")).toHaveTextContent(
      "Rows changed (1): demand_rate group_id=G-OLD service_id=S-HC",
    );
    expect(within(panel).getByTestId("parameter-set-left-out")).toHaveTextContent(
      "availability facility_id=F2: facility F2 is not in the package",
    );
    expect(screen.getByTestId("draft-changelog-study-area-a")).toHaveTextContent(
      "parameter set version 2",
    );
  });

  it("says where the buffer's time limit comes from (#307)", async () => {
    const fallback = {
      limit_min: 45,
      source: "hub_setting",
      parameter_set_version: 3,
      fallback: "no_upper_bound",
    };
    stubApi({
      "GET /hub/study-areas": () => [
        PENDING_AREA,
        {
          ...PENDING_AREA,
          id: "study-area-b",
          buffer_limit: fallback,
          pending: {
            ...PENDING_AREA.pending,
            buffer_limit: fallback,
            changelog: "buffer time limit 40 -> 45 min",
            buffer_limit_previous_min: 40,
          },
        },
      ],
      "GET /hub/coverage": () => [],
      "GET /hub/study-areas/[^/]+/parameter-sets": () => [SET_V2],
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    expect(
      await screen.findByText(/\(travel time\) · limit 40 min \(parameter set version 2\)/),
    ).toBeInTheDocument();
    const a = within(screen.getByTestId("parameter-set-study-area-a"));
    expect(a.getByTestId("buffer-limit-pending")).toHaveTextContent(
      "Buffer of the next package: limit 40 min (parameter set version 2). The last package has 45 min.",
    );
    expect(a.queryByTestId("buffer-limit-fallback")).toBeNull();
    const b = within(screen.getByTestId("parameter-set-study-area-b"));
    expect(b.getByTestId("buffer-limit-pending")).toHaveTextContent("limit 45 min (hub setting)");
    expect(b.getByTestId("buffer-limit-fallback")).toHaveTextContent(
      "A walking or car T₀ in version 3 of the parameter set is lognormal, so it has no upper value. The limit is the larger of the hub setting",
    );
    expect(screen.getByTestId("draft-changelog-study-area-b")).toHaveTextContent(
      "buffer time limit 40 → 45 min",
    );
  });

  it("says which spatial units of the next package lack all residents (#309)", async () => {
    const checks = [
      {
        code: "hub.publish.no_total_population",
        severity: "warning",
        message:
          "spatial units without the number of all residents: 2 (A2, C1). The accessibility model cannot run on this package",
        params: { count: 2, units: "A2, C1" },
      },
    ];
    stubApi({
      "GET /hub/study-areas": () => [
        { ...PENDING_AREA, pending: { ...PENDING_AREA.pending, checks } },
        { ...PENDING_AREA, id: "study-area-b" },
      ],
      "GET /hub/coverage": () => [],
      "GET /hub/study-areas/[^/]+/parameter-sets": () => [SET_V2],
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    expect(await screen.findByTestId("next-checks-study-area-a")).toHaveTextContent(
      "Spatial units without the number of all residents: 2 (A2, C1). The accessibility model cannot run on this package.",
    );
    expect(screen.queryByTestId("next-checks-study-area-b")).toBeNull();
  });

  it("says which spatial units of the next package lack an origin (#194)", async () => {
    const checks = [
      {
        code: "hub.publish.origins_missing",
        severity: "error",
        message:
          "1 spatial unit(s) of the package have no origin, while others have: B2. Register a version of the origins source with all of them and run the base step again",
        params: { count: 1, units: "B2" },
      },
    ];
    stubApi({
      "GET /hub/study-areas": () => [
        { ...PENDING_AREA, pending: { ...PENDING_AREA.pending, checks } },
      ],
      "GET /hub/coverage": () => [],
      "GET /hub/study-areas/[^/]+/parameter-sets": () => [SET_V2],
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    const shown = await screen.findByTestId("next-checks-study-area-a");
    expect(shown).toHaveTextContent("Errors (1)");
    expect(shown).toHaveTextContent("1 spatial unit(s) of the package have no origin");
  });

  it("warns when the limit is larger than that of the base step, and says what to do (#368)", async () => {
    const area = { ...PENDING_AREA, buffer_limit: { ...FROM_SET, limit_min: 60 } };
    stubApi({
      "GET /hub/study-areas": () => [
        {
          ...area,
          base_steps_below: [
            { municipality_id: "M-A", limit_min: 45 },
            { municipality_id: "M-B", limit_min: null },
          ],
        },
        { ...area, id: "study-area-b", name: "Study area B", base_steps_below: [] },
      ],
      "GET /hub/coverage": () => [],
      "GET /hub/study-areas/[^/]+/parameter-sets": () => [SET_V2],
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    const card = await screen.findByRole("region", { name: "Study area A (study-area-a)" });
    const warning = within(card).getByTestId("base-step-warning");
    expect(warning).toHaveTextContent(
      "The limit of 60 min is larger than the limit of the base step (M-A: 45 min). Neighbours between the two limits may be missing from the hub. Set SOLIDARITYNODE_HUB_BUFFER_TIME_LIMIT_MIN to 60 or more, restart the hub and run the base step again: M-A.",
    );
    expect(warning).toHaveTextContent(
      "The base step ran without a time limit, with another buffer rule: M-B.",
    );
    const other = screen.getByRole("region", { name: "Study area B (study-area-b)" });
    expect(within(other).queryByTestId("base-step-warning")).toBeNull();
  });

  it("checks an upload, lists rows the package lacks and saves only the ticked ones", async () => {
    const { calls } = stubApi({
      "GET /hub/study-areas": () => [
        {
          ...PENDING_AREA,
          pending: { ...PENDING_AREA.pending, parameters: null, parameters_left_out: [] },
        },
      ],
      "GET /hub/coverage": () => [],
      "GET /hub/study-areas/study-area-a/parameter-sets": () => [],
      "POST /hub/study-areas/study-area-a/parameter-sets/check": () => ({
        summary: SUMMARY,
        unmatched: [
          {
            line: 39,
            row: "availability facility_id=F2",
            missing: [{ column: "facility_id", id: "F2" }],
          },
        ],
        changes: null,
        latest_version: null,
        buffer_limit: { ...FROM_SET, parameter_set_version: 1 },
        base_steps_below: [{ municipality_id: "M-A", limit_min: 30 }],
      }),
      "POST /hub/study-areas/study-area-a/parameter-sets": () => SET_V2,
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    const panel = await screen.findByTestId("parameter-set-study-area-a");
    expect(await within(panel).findByText(/No parameter set yet/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.upload(
      within(panel).getByLabelText("values.csv"),
      new File(["parameter\n"], "values.csv", { type: "text/csv" }),
    );
    await user.upload(
      within(panel).getByLabelText("services.csv"),
      new File(["service_id\n"], "services.csv", { type: "text/csv" }),
    );
    await user.type(within(panel).getByLabelText(/^Name/), "Demo values");
    await user.type(within(panel).getByLabelText(/^Version/), "1.0");
    await user.type(within(panel).getByLabelText(/^Licence/), "CC-BY-4.0");
    await user.type(within(panel).getByLabelText(/^Attribution/), "Demo");
    // jsdom does not count files set by user.upload for a required file input, so the
    // button's form validation would stop the submit: submit the form itself.
    fireEvent.submit(within(panel).getByRole("form", { name: "Upload a parameter set" }));
    const unmatched = await within(panel).findByTestId("parameter-unmatched");
    expect(within(panel).getByTestId("buffer-limit-check")).toHaveTextContent(
      "Buffer with these files: limit 40 min (parameter set version 1).",
    );
    expect(within(panel).getByTestId("base-step-warning")).toHaveTextContent(
      "The limit of 40 min is larger than the limit of the base step (M-A: 30 min).",
    );
    expect(unmatched).toHaveTextContent(
      "Rows naming a facility or area that the package does not have: 1",
    );
    await user.click(within(unmatched).getByRole("checkbox", { name: /Keep line 39/ }));
    await user.click(within(panel).getByRole("button", { name: "Save as version 1" }));
    await waitFor(() => {
      expect(calls.some((c) => c.method === "POST" && c.path.endsWith("/parameter-sets"))).toBe(
        true,
      );
    });
    const saved = calls.find((c) => c.method === "POST" && c.path.endsWith("/parameter-sets"));
    expect(saved?.body).toMatchObject({
      values_csv: "parameter\n",
      services_csv: "service_id\n",
      source: { name: "Demo values", version: "1.0", licence: "CC-BY-4.0", attribution: "Demo" },
      keep_lines: [39],
    });
  });
});

describe("footer", () => {
  it("links to the user guide of the running version, in the UI language", () => {
    stubApi({ "GET /version": () => ({ version: "0.1.0", git_commit: "abc", app_env: "test" }) });
    renderWithSession(<Layout />, { session: { config: HUB_CONFIG, user: ADMIN } });
    expect(screen.getByTestId("user-guide")).toHaveAttribute(
      "href",
      "https://solidaritynode.github.io/snode/dev/",
    );
    expect(screen.getByRole("link", { name: "Onboarding" })).toBeInTheDocument();
    expect(screen.queryByTestId("data-version")).not.toBeInTheDocument();
  });
});
