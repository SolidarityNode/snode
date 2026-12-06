import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { renderWithSession, stubApi } from "../test/utils";
import { AdminPage } from "./AdminPage";

function version(id: number, v: string, active: boolean) {
  return {
    id,
    package_id: "demo-study-area-a",
    version: v,
    schema_version: "2.0",
    created: "2026-11-24",
    active,
    imported_at: `2026-11-2${String(id)}T10:00:00Z`,
    synthetic: true,
    study_area: {},
    changelog: [],
    processing_notes: [],
    sources: [],
    layer_licences: [],
    coverage: [],
    edge_effect_units: [],
  };
}

describe("AdminPage rollback", () => {
  it("makes an earlier version active again after confirmation", async () => {
    let versions = [version(1, "1.0.0", false), version(2, "1.1.0", true)];
    const { calls } = stubApi({
      "GET /data-versions": () => versions,
      "GET /packages/available": () => [],
      "GET /users": () => [],
      "GET /storage": () => ({
        results_dir: "/data/results",
        runs_with_samples: 3,
        samples_files: 3,
        samples_bytes: 2_500_000,
        total_bytes: 10_000_000_000,
        free_bytes: 7_250_000_000,
      }),
      "POST /data-versions/1/activate": () => {
        versions = [version(1, "1.0.0", true), version(2, "1.1.0", false)];
        return {
          data_version_id: 1,
          noop: false,
          baseline_run_id: "run-1",
          revalidation: [{ scenario_id: "s4", name: "F4 staff +1", problems: ["facility F4"] }],
        };
      },
    });
    renderWithSession(<AdminPage />, {
      session: {
        user: {
          id: 1,
          name: "admin",
          email: "admin@example.invalid",
          role: "admin",
          active: true,
          language: null,
        },
      },
    });
    const table = await screen.findByRole("table", { name: /Imported versions/ });
    const rows = within(table).getAllByRole("row");
    expect(within(rows[2] as HTMLElement).queryByRole("button")).not.toBeInTheDocument(); // active
    await userEvent.click(await screen.findByRole("button", { name: "Make 1.0.0 active again" }));
    expect(screen.getByRole("alertdialog")).toHaveTextContent(
      "Make demo-study-area-a 1.0.0 the active data again?",
    );
    expect(calls.some((c) => c.method === "POST")).toBe(false); // nothing before confirming
    await userEvent.click(screen.getByRole("button", { name: "Yes, make it active" }));
    expect(await screen.findByTestId("import-outcome")).toHaveTextContent(
      "Data version 1.0.0 is active again.",
    );
    expect(screen.getByRole("link", { name: "Baseline run for the new data" })).toHaveAttribute(
      "href",
      "/runs/run-1",
    );
    expect(screen.getByText(/F4 staff \+1/)).toBeInTheDocument();
    expect(calls.filter((c) => c.path === "/data-versions/1/activate")).toHaveLength(1);
    expect(screen.getByTestId("storage")).toHaveTextContent(
      "Samples files: 3 · runs: 3 · space: 2.5 MB · free on the results volume: 7,250 MB.",
    );
  });
});

describe("AdminPage package of another study area", () => {
  it("warns at the top and imports only after the package id is typed", async () => {
    const preview = {
      staging_id: null,
      source: "other-1.0.0",
      package_id: "other-area",
      version: "1.0.0",
      schema_version: "2.0",
      created: "2026-11-24",
      synthetic: true,
      changelog: [],
      active: { package_id: "demo-study-area-a", version: "1.1.0" },
      status: "other_package",
      layers: {},
      coverage_changes: [],
      problems: [],
      warnings: ["this package (other-area) is for a different study area than the active data"],
    };
    const { calls } = stubApi({
      "GET /data-versions": () => [version(1, "1.1.0", true)],
      "GET /packages/available": () => [
        { name: "other-1.0.0", package_id: "other-area", version: "1.0.0", created: "2026-11-24" },
      ],
      "GET /users": () => [],
      "GET /storage": () => ({
        results_dir: "/data/results",
        runs_with_samples: 0,
        samples_files: 0,
        samples_bytes: 0,
        total_bytes: 1,
        free_bytes: 1,
      }),
      "POST /packages/preview": () => preview,
      "POST /packages/import": () => ({
        data_version_id: 2,
        noop: false,
        baseline_run_id: null,
        revalidation: [],
      }),
    });
    renderWithSession(<AdminPage />, {
      session: {
        user: {
          id: 1,
          name: "admin",
          email: "admin@example.invalid",
          role: "admin",
          active: true,
          language: null,
        },
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Preview other-1.0.0" }));
    const panel = await screen.findByTestId("package-preview");
    const warning = within(panel).getByTestId("other-study-area");
    expect(warning).toHaveTextContent(
      "different study area than the active data (demo-study-area-a)",
    );
    expect(panel.firstElementChild?.nextElementSibling).toBe(warning); // right under the title
    const confirm = within(panel).getByRole("button", { name: "Confirm import" });
    expect(confirm).toBeDisabled();
    const input = within(warning).getByRole("textbox");
    await userEvent.type(input, "demo-study-area-a");
    expect(confirm).toBeDisabled();
    await userEvent.clear(input);
    await userEvent.type(input, "other-area");
    expect(confirm).toBeEnabled();
    await userEvent.click(confirm);
    await screen.findByTestId("import-outcome");
    const sent = calls.find((c) => c.path === "/packages/import");
    expect(sent?.body).toEqual({ name: "other-1.0.0", confirm_package_id: "other-area" });
  });
});

describe("AdminPage in Greek", () => {
  afterEach(() => {
    localStorage.clear();
  });

  it("names changed fields and the file button in Greek", async () => {
    localStorage.setItem("sn-lang", "el");
    stubApi({
      "GET /data-versions": () => [version(1, "1.0.0", true)],
      "GET /packages/available": () => [
        { name: "demo-1.1.0", package_id: "demo", version: "1.1.0", created: "2026-12-01" },
      ],
      "GET /users": () => [],
      "GET /storage": () => ({
        results_dir: "/data/results",
        runs_with_samples: 0,
        samples_files: 0,
        samples_bytes: 0,
        total_bytes: 1,
        free_bytes: 1,
      }),
      "POST /packages/preview": () => ({
        staging_id: null,
        source: "demo-1.1.0",
        package_id: "demo",
        version: "1.1.0",
        schema_version: "2.0",
        created: "2026-12-01",
        synthetic: true,
        changelog: [],
        active: { package_id: "demo", version: "1.0.0" },
        status: "update",
        layers: {
          facilities: {
            added: ["F4"],
            changed: [{ id: "F2", fields: ["services", "geometry"] }],
            closed: [],
            removed: [],
            total: 4,
            unchanged: 1,
          },
        },
        coverage_changes: [],
        parameter_set: {
          values: 35,
          services: 2,
          per_parameter: { demand_rate: 8, t0: 3 },
          placeholders: 35,
        },
        problems: [],
        warnings: [],
      }),
    });
    renderWithSession(<AdminPage />, {
      session: {
        user: {
          id: 1,
          name: "admin",
          email: "admin@example.invalid",
          role: "admin",
          active: true,
          language: null,
        },
      },
    });
    expect(await screen.findByText("Επιλογή αρχείου")).toBeVisible();
    expect(screen.getByText("Δεν επιλέχθηκε αρχείο")).toBeVisible();
    await userEvent.click(await screen.findByRole("button", { name: "Προεπισκόπηση demo-1.1.0" }));
    const panel = await screen.findByTestId("package-preview");
    expect(panel).toHaveTextContent("F2 (Υπηρεσίες και στοιχεία δυναμικότητας, Γεωμετρία)");
    expect(panel).not.toHaveTextContent("services");
    expect(within(panel).getByTestId("parameter-set")).toHaveTextContent(
      "Σύνολο παραμέτρων: 35 τιμές σε 2 παραμέτρους, ρύθμιση 2 υπηρεσιών· 35 σημειωμένες ως ενδεικτικές τιμές.",
    );
    expect(within(panel).getByText("demand_rate")).toBeInTheDocument();
  });
});

describe("AdminPage results storage", () => {
  it("lists runs with their samples and lets the admin keep them", async () => {
    const stored = {
      run_id: "r1",
      scenario_name: "Close E02",
      package_version: "1.0.0",
      created_at: "2026-12-01T09:00:00Z",
      samples_bytes: 2_500_000,
      samples_state: "available",
      samples_expires_at: "2026-12-31T09:00:00Z",
      samples_deleted_at: null,
      samples_keep: false,
    };
    let keep = false;
    const { calls } = stubApi({
      "GET /data-versions": () => [version(1, "1.0.0", true)],
      "GET /packages/available": () => [],
      "GET /users": () => [],
      "GET /storage": () => ({
        results_dir: "/data/results",
        runs_with_samples: 1,
        samples_files: 1,
        samples_bytes: 2_500_000,
        total_bytes: 1,
        free_bytes: 1,
        retention_days: 30,
        runs: [
          {
            ...stored,
            samples_keep: keep,
            samples_expires_at: keep ? null : stored.samples_expires_at,
          },
        ],
      }),
      "PUT /runs/r1/samples/keep": () => {
        keep = true;
        return {};
      },
    });
    renderWithSession(<AdminPage />, {
      session: {
        user: {
          id: 1,
          name: "admin",
          email: "admin@example.invalid",
          role: "admin",
          active: true,
          language: null,
        },
      },
    });
    const table = await screen.findByTestId("storage-runs");
    expect(table).toHaveTextContent("Samples kept until 31/12/2026");
    expect(
      screen.getByText(/deleted 30 days after they are written, unless kept/),
    ).toBeInTheDocument();
    await userEvent.click(
      within(table).getByRole("checkbox", { name: /Keep the samples of Close E02/ }),
    );
    expect(calls.some((c) => c.method === "PUT" && c.path === "/runs/r1/samples/keep")).toBe(true);
    expect(
      await within(table).findByText("Samples kept by an administrator (no expiry date)"),
    ).toBeInTheDocument();
  });
});

describe("AdminPage users (ADR 0023)", () => {
  const ADMIN = {
    id: 1,
    name: "admin",
    email: "admin@example.invalid",
    role: "admin" as const,
    active: true,
    language: null,
  };
  const VIEWER = {
    id: 2,
    name: "Vera",
    email: "vera@example.invalid",
    role: "viewer" as const,
    active: true,
    language: null,
  };

  function stub() {
    let users: (typeof ADMIN | typeof VIEWER | Record<string, unknown>)[] = [ADMIN, VIEWER];
    return stubApi({
      "GET /data-versions": () => [],
      "GET /packages/available": () => [],
      "GET /storage": () => ({
        results_dir: "/data/results",
        runs_with_samples: 0,
        samples_files: 0,
        samples_bytes: 0,
        total_bytes: 1,
        free_bytes: 1,
      }),
      "GET /users": () => users,
      "POST /users": () => {
        const created = {
          id: 3,
          name: "Nikos",
          email: "nikos@example.invalid",
          role: "analyst" as const,
          active: true,
          language: null,
        };
        users = [...users, created];
        return created;
      },
      "PATCH /users/2": () => {
        users = [ADMIN, { ...VIEWER, active: false }];
        return users[1];
      },
    });
  }

  it("adds a user with an e-mail address, a name and a role; no password", async () => {
    const { calls } = stub();
    renderWithSession(<AdminPage />, { session: { user: ADMIN } });
    const form = (await screen.findByRole("heading", { name: "New user" })).closest("form");
    expect(form).not.toBeNull();
    const add = within(form as HTMLElement);
    expect(add.queryByLabelText(/password/i)).not.toBeInTheDocument();
    await userEvent.type(add.getByLabelText("E-mail address"), "nikos@example.invalid");
    await userEvent.type(add.getByLabelText("Name"), "Nikos");
    await userEvent.selectOptions(add.getByLabelText("Role"), "analyst");
    await userEvent.click(add.getByRole("button", { name: "Create user" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "User added. A welcome e-mail was sent to nikos@example.invalid.",
    );
    const post = calls.find((c) => c.method === "POST" && c.path === "/users");
    expect(post?.body).toEqual({ email: "nikos@example.invalid", name: "Nikos", role: "analyst" });
    expect(await screen.findByRole("rowheader", { name: "Nikos" })).toBeVisible();
  });

  it("blocks another user, never oneself", async () => {
    const { calls } = stub();
    renderWithSession(<AdminPage />, { session: { user: ADMIN } });
    expect(await screen.findByRole("rowheader", { name: "Vera" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Block admin" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Block Vera" }));
    const patch = calls.find((c) => c.method === "PATCH");
    expect(patch?.body).toEqual({ active: false });
    expect(await screen.findByRole("button", { name: "Unblock Vera" })).toBeVisible();
    const row = screen.getByRole("rowheader", { name: "Vera" }).closest("tr") as HTMLElement;
    expect(within(row).getByText("blocked")).toBeVisible();
  });
});
