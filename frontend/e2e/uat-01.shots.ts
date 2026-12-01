import { mkdirSync } from "node:fs";
import { join } from "node:path";

import { expect, test, type Browser, type Locator, type Page } from "@playwright/test";

import el from "../src/i18n/el.json" with { type: "json" };
import en from "../src/i18n/en.json" with { type: "json" };

// User-guide screenshots (issue #12): walks the states of UAT 01 (docs/uat/01-platform.md) on a
// fresh stack seeded with demo package 1.0.0 and writes NN-name.png, in English to SHOTS_OUT and
// in Greek to SHOTS_OUT/el. Run by `make uat-screenshots` (one fresh stack per language); never
// against your own `make up` data. Selectors come from the translation files, so the same walk
// works in both languages.
const LANG = process.env.SHOTS_LANG === "el" ? "el" : "en";
const BASE_OUT = process.env.SHOTS_OUT ?? join(process.cwd(), "screenshots-out");
const OUT = LANG === "el" ? join(BASE_OUT, "el") : BASE_OUT;
const catalog: Record<string, string | undefined> = LANG === "el" ? el : en;
const english: Record<string, string> = en;

const ANALYST = { username: "demo-analyst", password: "demo-analyst-pass" };
const ADMIN = { username: "demo-admin", password: "demo-admin-pass" };
const VIEWER = { username: "uat-viewer", password: "uat-viewer-pass" };

/** The UI text of a message key in the walk's language, with {placeholders} filled in. */
function t(key: string, vars: Record<string, string | number> = {}): string {
  const text = catalog[key];
  if (text === undefined) throw new Error(`unknown message key ${key}`);
  return text.replace(/\{(\w+)\}/g, (_, name: string) => String(vars[name] ?? `{${name}}`));
}

// English fragments that must not appear on a Greek screen: the fixed parts (between
// placeholders) of every message whose Greek text differs. Package data (group and service
// names, changelog) is in English in the demo packages and is not checked.
const ENGLISH_FRAGMENTS = Object.entries(english)
  .filter(([key, value]) => el[key as keyof typeof el] !== value)
  .flatMap(([, value]) => value.split(/\{\w+\}/))
  .map((fragment) => fragment.trim())
  .filter((fragment) => fragment.length >= 16 && /[a-z]{4}/.test(fragment));
const englishLeft: string[] = [];

async function newPage(browser: Browser): Promise<Page> {
  const context = await browser.newContext({
    viewport: { width: 1400, height: 1000 },
    deviceScaleFactor: 1,
    locale: LANG === "el" ? "el-GR" : "en-GB",
    timezoneId: "UTC",
  });
  // The UI language is read from localStorage on load (frontend/src/i18n/I18nProvider.tsx).
  await context.addInitScript((lang) => {
    if (sessionStorage.getItem("sn-shots-lang-set") === null) {
      localStorage.setItem("sn-lang", lang);
      sessionStorage.setItem("sn-shots-lang-set", "1");
    }
  }, LANG);
  return context.newPage();
}

/**
 * The form control of a label. Labels wrap their control, so a select's accessible name also
 * holds its selected option and a label can match several elements: keep the kind asked for.
 */
function control(page: Page, text: string, kind: "select" | "input" | "textarea"): Locator {
  return page.getByLabel(text).and(page.locator(kind));
}

function select(page: Page, text: string): Locator {
  return control(page, text, "select");
}

async function logIn(page: Page, user: { username: string; password: string }): Promise<void> {
  await page.goto("/login");
  await page.getByLabel(t("login.username"), { exact: true }).fill(user.username);
  await page.getByLabel(t("login.password"), { exact: true }).fill(user.password);
  await page.getByRole("button", { name: t("login.submit") }).click();
  await expect(page.getByRole("heading", { name: t("study.title") })).toBeVisible();
}

/** Wait until the page is quiet: no requests in flight, map layers drawn, no animation. */
async function settle(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle");
  for (const map of await page.locator(".leaflet-container").all()) {
    await expect(map.locator(".leaflet-overlay-pane path").first()).toBeAttached();
  }
  await page.waitForTimeout(500);
}

async function shot(page: Page, name: string): Promise<void> {
  await settle(page);
  mkdirSync(OUT, { recursive: true });
  await page.screenshot({
    path: join(OUT, `${name}.png`),
    fullPage: true,
    animations: "disabled",
    caret: "hide",
  });
  if (LANG === "el") {
    const text = await page.locator("body").innerText();
    for (const fragment of ENGLISH_FRAGMENTS) {
      if (text.includes(fragment)) englishLeft.push(`${name}: "${fragment}"`);
    }
  }
}

interface Run {
  id: string;
  status: string;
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
  return ((await response.json()) as Run).id;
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
    await expect(page.getByRole("heading", { name: el["study.title"] })).toBeVisible();
    await shot(page, "03-study-area-greek");
    await select(page, el["nav.language"]).selectOption("en");
    await expect(page.getByRole("heading", { name: t("study.title") })).toBeVisible();
  }

  // E. Scenario editor: UAT close E02 just before saving (UAT steps 15-22).
  await page.goto("/scenarios/new");
  await page.getByRole("textbox", { name: t("editor.name"), exact: true }).fill("UAT close E02");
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
    page.getByRole("heading", { name: t("editor.title_edit", { name: "UAT close E02" }) }),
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
  const e02 = await scenarioId(page, "UAT close E02");

  // UAT step 25: UAT F3 staff (refers to F3, which data 1.1.0 closes).
  await page.goto("/scenarios/new");
  await page.getByRole("textbox", { name: t("editor.name"), exact: true }).fill("UAT F3 staff");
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

  // J. Administration: a viewer, then preview and import demo package 1.1.0.
  const admin = await newPage(browser);
  await logIn(admin, ADMIN);
  const created = await admin.request.post("/api/users", { data: { ...VIEWER, role: "viewer" } });
  expect(created.ok(), await created.text()).toBe(true);
  await admin.goto("/admin");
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

  if (englishLeft.length > 0) {
    console.log(`English text on Greek screens:\n  ${englishLeft.join("\n  ")}`);
  }
  expect(englishLeft, "English UI text on a Greek screen").toEqual([]);
});
