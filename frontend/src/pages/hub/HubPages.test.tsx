import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderWithSession, stubApi } from "../../test/utils";
import { Layout } from "../../components/Layout";
import { ChangesetView } from "./ChangesetView";
import { HubCoveragePage } from "./HubCoveragePage";
import { HubInstallationsPage } from "./HubInstallationsPage";
import { HubChangesetPage } from "./HubFacilitiesPage";
import { useState } from "react";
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
    stubApi({ "GET /hub/installations": () => [], "GET /hub/changesets": () => [] });
    renderWithSession(<HubInstallationsPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    expect(await screen.findByText("No installation is registered yet.")).toBeInTheDocument();
    expect(screen.getByText("No submission has been received yet.")).toBeInTheDocument();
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
          buffer_time_limit_min: 45,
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
    });
    renderWithSession(<HubStudyAreasPage />, { session: { config: HUB_CONFIG, user: ADMIN } });
    expect(
      await screen.findByText(/buffer: M-B \(travel time, limit 45 min\)/),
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
    expect(screen.getByText("Build report")).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /^1\.0\.0/ })).toHaveTextContent(
      "Stops farther than 400 m from the walking network, left out: 1 (ST-IND (700 m)).",
    );
    expect(screen.getByRole("button", { name: "Publish 1.1.0" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download 1.0.0 (.zip)" })).toHaveAttribute(
      "href",
      "/api/hub/study-areas/study-area-a/packages/1.0.0/download",
    );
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
