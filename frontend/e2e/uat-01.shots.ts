import { expect, test, type Page } from "@playwright/test";

import {
  ADMIN,
  ANALYST,
  LANG,
  control,
  expectNoEnglishLeft,
  greek,
  logIn as signIn,
  newPage,
  select,
  shot,
  t,
  type User,
} from "./shots-helpers";

// User-guide screenshots (issue #12): walks the states of UAT 01 (docs/uat/01-platform.md) on a
// fresh stack seeded with demo package 1.0.0 and writes NN-name.png, in English to SHOTS_OUT and
// in Greek to SHOTS_OUT/el. Run by `make uat-screenshots` (one fresh stack per language); never
// against your own `make up` data. Selectors come from the translation files, so the same walk
// works in both languages.
const VIEWER: User = "uat-viewer";
// Scenario names are typed by the walk, so they follow its language (no English on Greek screens).
const CLOSE_E02 = LANG === "el" ? "UAT κλείσιμο E02" : "UAT close E02";
const F3_STAFF = LANG === "el" ? "UAT προσωπικό F3" : "UAT F3 staff";

async function logIn(page: Page, user: User): Promise<void> {
  await signIn(page, user);
  await expect(page.getByRole("heading", { name: t("study.title") })).toBeVisible();
}

interface Run {
  id: string;
  status: string;
  travel_times_run_id?: string | null;
}

async function waitForRun(page: Page, id: string, status: string): Promise<void> {
  await expect
    .poll(
      async () => {
        const response = await page.request.get(`/api/runs/${id}`);
        return ((await response.json()) as Run).status;
      },
      { timeout: 120_000, intervals: [500] },
    )
    .toBe(status);
  await expect(page.getByTestId("run-status")).toHaveText(t(`status.${status}`));
}

async function startRun(page: Page, body: Record<string, unknown>): Promise<string> {
  const response = await page.request.post("/api/runs", { data: { force: false, ...body } });
  expect(response.ok(), await response.text()).toBe(true);
  // A scenario runs with Paper 1 (#78); these screens show its travel times, in the companion
  // run of the diagnostic model.
  const run = (await response.json()) as Run;
  return run.travel_times_run_id ?? run.id;
}

/** Older people, Home care and an indicator (by id, so the same in every language). */
async function show(page: Page, indicator: string): Promise<void> {
  await select(page, t("results.group")).selectOption("G-OLD");
  await select(page, t("results.service")).selectOption("S-HC");
  await select(page, t("results.indicator")).selectOption(indicator);
}

async function scenarioId(page: Page, name: string): Promise<string> {
  const response = await page.request.get("/api/scenarios");
  const list = (await response.json()) as { id: string; name: string }[];
  const found = list.find((s) => s.name === name);
  if (!found) throw new Error(`scenario ${name} not found`);
  return found.id;
}

test("UAT 01 screenshots", async ({ browser }) => {
  test.setTimeout(600_000);
  const page = await newPage(browser);

  // B. Log in.
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: t("login.title") })).toBeVisible();
  await shot(page, "01-login");
  await logIn(page, ANALYST);

  // C. Study area with data 1.0.0; in the English walk also switched to Greek (UAT step 13).
  await shot(page, "02-study-area");
  if (LANG === "en") {
    await select(page, t("nav.language")).selectOption("el");
    await expect(page.getByRole("heading", { name: greek["study.title"] })).toBeVisible();
    await shot(page, "03-study-area-greek");
    await select(page, greek["nav.language"]).selectOption("en");
    await expect(page.getByRole("heading", { name: t("study.title") })).toBeVisible();
  }

  // Find a service: Home care from A3 on Monday at 20:30 (the nearest facility has closed).
  await page.goto("/find-service");
  await select(page, t("results.service")).selectOption("S-HC");
  await select(page, t("find.start")).selectOption("A3");
  await select(page, t("find.day")).selectOption("mo");
  await control(page, t("find.time"), "input").fill("20:30");
  await expect(page.getByTestId("find-list")).toBeVisible();
  await shot(page, "20-find-service");

  // E. Scenario editor: UAT close E02 just before saving (UAT steps 15-22).
  await page.goto("/scenarios/new");
  await page.getByRole("textbox", { name: t("editor.name"), exact: true }).fill(CLOSE_E02);
  await select(page, t("editor.visibility")).selectOption("shared");
  await page.getByText(t("editor.facilities_and_edges")).click();
  await page.getByRole("button", { name: t("editor.close_edge", { id: "E02" }) }).click();
  await select(page, t("editor.rationing")).selectOption("uniform");
  await page.getByRole("button", { name: t("editor.select", { id: "F1" }) }).click();
  await control(page, t("editor.severity"), "input").fill("0.5");
  await page.getByRole("button", { name: t("editor.add_change") }).click();
  await expect(page.getByTestId("validation-ok")).toBeVisible();
  await page.getByText(t("editor.facilities_and_edges")).click();
  await shot(page, "04-scenario-editor");
  await page.getByRole("button", { name: t("editor.save"), exact: true }).click();
  await expect(page.getByText(t("editor.saved", { version: 1 }))).toBeVisible();
  // Saving moves to /scenarios/<id> and reloads the scenario: edit only after that.
  await expect(page).toHaveURL(/\/scenarios\/[0-9a-f-]{36}$/);
  await expect(
    page.getByRole("heading", { name: t("editor.title_edit", { name: CLOSE_E02 }) }),
  ).toBeVisible();
  const description = control(page, t("editor.description"), "textarea");
  await expect(async () => {
    await page.waitForLoadState("networkidle");
    await description.fill("second version");
    await page.waitForTimeout(500);
    await expect(description).toHaveValue("second version", { timeout: 100 });
  }).toPass({ timeout: 20_000 });
  await page.getByRole("button", { name: t("editor.save_version") }).click();
  await expect(page.getByText(t("editor.saved", { version: 2 }))).toBeVisible();
  const e02 = await scenarioId(page, CLOSE_E02);

  // UAT step 25: UAT F3 staff (refers to F3, which data 1.1.0 closes).
  await page.goto("/scenarios/new");
  await page.getByRole("textbox", { name: t("editor.name"), exact: true }).fill(F3_STAFF);
  await page.getByText(t("editor.facilities_and_edges")).click();
  await page.getByRole("button", { name: t("editor.select", { id: "F3" }) }).click();
  await select(page, t("editor.mode")).selectOption("absolute");
  await control(page, t("editor.amount"), "input").fill("1");
  await page.getByRole("button", { name: t("editor.add_change") }).click();
  await expect(page.getByTestId("validation-ok")).toBeVisible();
  await page.getByRole("button", { name: t("editor.save"), exact: true }).click();
  await expect(page.getByText(t("editor.saved", { version: 1 }))).toBeVisible();

  // G. A run that stays "running": seed 2, 60 s pause after each step; then cancelled.
  const slow = await startRun(page, { scenario_id: e02, seed: 2, config: { step_delay_s: 60 } });
  await page.goto(`/runs/${slow}`);
  await waitForRun(page, slow, "running");
  await shot(page, "05-run-running");
  await page.getByRole("button", { name: t("run.cancel") }).click();
  await waitForRun(page, slow, "cancelled");
  await shot(page, "09-run-cancelled");

  // F. The run of UAT step 26 (seed 1, the default pause) and its results.
  const run1 = await startRun(page, { scenario_id: e02, seed: 1, config: {} });
  await page.goto(`/runs/${run1}`);
  await waitForRun(page, run1, "succeeded");
  await show(page, "travel_time_walk_min");
  await expect(page.getByTestId("results-table").locator('tr[data-unit="A3"]')).toContainText("66");
  await shot(page, "06-run-results");
  // The nearest facility and route of A3, with the scenario (#254).
  await page.getByTestId("unit-route").getByLabel(t("route.choose")).selectOption("A3");
  await expect(page.getByTestId("route-sentence")).toContainText("66");
  await shot(page, "21-run-route");
  await show(page, "diagnostic_noise");
  await shot(page, "07-run-noise-intervals");

  // D. Scenarios list.
  await page.goto("/scenarios");
  await expect(page.getByTestId("latest-run").first()).toBeVisible();
  await shot(page, "08-scenarios-list");

  // H. Compare with the baseline.
  await page.goto(`/runs/${run1}`);
  await page.getByRole("link", { name: t("run.compare_baseline") }).click();
  await expect(page.getByRole("heading", { name: t("compare.title") })).toBeVisible();
  await show(page, "travel_time_walk_min");
  await expect(page.getByTestId("compare-table")).toBeVisible();
  await shot(page, "10-compare-baseline");
  // A3 selected: on map B (the current situation) and on map A (the scenario) (#254).
  await page.getByTestId("unit-route").getByLabel(t("route.choose")).selectOption("A3");
  await expect(page.getByTestId("route-sentence")).toContainText("66");
  await shot(page, "22-compare-route");

  // J. Administration: a viewer, then preview and import demo package 1.1.0.
  const admin = await newPage(browser);
  await logIn(admin, ADMIN);
  const created = await admin.request.post("/api/users", {
    data: { email: `${VIEWER}@example.invalid`, name: VIEWER, role: "viewer" },
  });
  expect(created.ok(), await created.text()).toBe(true);
  await admin.goto("/admin");
  // The Users panel with the form filled in for a new analyst (onboarding guide, issue #38).
  const users = admin.locator('section[aria-labelledby="users-title"]');
  const form = users.locator("form");
  await form.getByLabel(t("admin.email")).fill("uat-analyst@example.invalid");
  await form.getByLabel(t("admin.name")).fill("uat-analyst");
  await form.getByLabel(t("admin.role")).selectOption("analyst");
  await shot(admin, "17-admin-users", users);
  await form.getByRole("button", { name: t("admin.create_user") }).click();
  await expect(users.getByRole("rowheader", { name: "uat-analyst" })).toBeVisible();
  await admin.getByRole("button", { name: t("admin.preview", { name: "demo-1.1.0" }) }).click();
  await expect(admin.getByTestId("package-preview")).toBeVisible();
  await shot(admin, "11-admin-preview");
  await admin.getByRole("button", { name: t("admin.confirm_import") }).click();
  await expect(admin.getByTestId("import-outcome")).toBeVisible();
  await shot(admin, "12-admin-imported");
  const versions = await admin.request.get("/api/data-versions/active");
  const active = (await versions.json()) as { id: number };
  await expect
    .poll(
      async () => {
        const query = `baseline=true&data_version_id=${String(active.id)}`;
        const response = await admin.request.get(`/api/runs?${query}`);
        return ((await response.json()) as Run[]).some((r) => r.status === "succeeded");
      },
      { timeout: 120_000, intervals: [1000] },
    )
    .toBe(true);

  // K. After the update: study area 1.1.0, rerun on 1.1.0, compare across versions.
  await page.goto("/");
  await expect(page.getByTestId("layer-licences")).toBeVisible();
  await shot(page, "13-study-area-1-1-0");
  await page.goto(`/runs/${run1}`);
  await page.getByRole("button", { name: t("run.rerun_on", { version: "1.1.0" }) }).click();
  await expect(page).not.toHaveURL(new RegExp(`/runs/${run1}$`));
  const rerun = /\/runs\/([0-9a-f-]+)$/.exec(page.url())?.[1] ?? "";
  await waitForRun(page, rerun, "succeeded");
  await show(page, "travel_time_walk_min");
  await expect(page.getByTestId("results-table").locator('tr[data-unit="A3"]')).toContainText("18");
  await shot(page, "14-rerun-1-1-0");
  await page.goto(`/runs/${rerun}/compare?with=${run1}`);
  await expect(page.getByRole("heading", { name: t("compare.title") })).toBeVisible();
  await show(page, "travel_time_walk_min");
  await expect(page.getByTestId("compare-table")).toBeVisible();
  await shot(page, "15-compare-cross-version");

  // L. The viewer opens the run of UAT step 26.
  const viewer = await newPage(browser);
  await logIn(viewer, VIEWER);
  await viewer.goto(`/runs/${run1}`);
  await waitForRun(viewer, run1, "succeeded");
  await show(viewer, "travel_time_walk_min");
  await shot(viewer, "16-viewer-run");
  // The method page, from the link in the diagnostic banner (#171).
  await viewer.getByRole("link", { name: t("diagnostic.method_link") }).click();
  await expect(viewer.getByRole("heading", { name: t("method.next_title") })).toBeVisible();
  await shot(viewer, "19-method");

  // M. Rollback: make data 1.0.0 active again (onboarding guide, issue #38).
  await admin.goto("/admin");
  await admin.getByRole("button", { name: t("admin.activate", { version: "1.0.0" }) }).click();
  await expect(admin.getByRole("alertdialog")).toBeVisible();
  await shot(admin, "18-admin-rollback");
  await admin.getByRole("button", { name: t("admin.activate_yes") }).click();
  await expect(admin.getByText(t("admin.activated", { version: "1.0.0" }))).toBeVisible();

  expectNoEnglishLeft();
});
