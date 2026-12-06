import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { ADMIN, ANALYST, expectNoEnglishLeft, logIn, newPage, shot } from "./shots-helpers";

// User-guide screenshots of the hub (issue #30): walks the states of UAT 02
// (docs/uat/02-hub-onboarding.md) on a fresh hub with the synthetic sources registered
// (SHOTS_HUB_URL) and a fresh, empty municipal installation connected to it (SHOTS_MUNI_URL),
// and writes NN-name.png to SHOTS_OUT (SHOTS_OUT/el in Greek). Run by `make uat-screenshots`
// (fresh stacks per language); never against your own stacks. The data is set up through the
// API in the order of the checklist, so changeset and facility numbers match it; only the
// screens of the user guide are visited and captured.
const HUB = process.env.SHOTS_HUB_URL ?? "http://127.0.0.1:18380";
const MUNI = process.env.SHOTS_MUNI_URL ?? "http://127.0.0.1:18480";
const HUB_MAIL = process.env.SHOTS_HUB_MAIL_URL ?? "http://127.0.0.1:18325";
const MUNI_MAIL = process.env.SHOTS_MUNI_MAIL_URL ?? "http://127.0.0.1:18425";
const DEMO =
  process.env.SHOTS_HUB_DEMO ?? join(process.cwd(), "..", "data", "synthetic", "demo", "hub");
const SOURCE = "Synthetic municipal register";

interface Changeset {
  id: number;
  kind: string;
  file_name: string | null;
  items: { item_no: number; conflict: unknown }[];
}

interface Submission {
  id: string;
  status: string;
}

function demoFile(name: string): Buffer {
  return readFileSync(join(DEMO, "imports", name));
}

/** The first two lines of the update file (HF-000002), with `from` replaced by `to`. */
function hoursFile(from: string, to: string): Buffer {
  const lines = demoFile("facilities-M-A-update.csv").toString("utf8").split("\n");
  return Buffer.from(`${lines.slice(0, 2).join("\n").replace(from, to)}\n`, "utf8");
}

async function api<T>(page: Page, method: "GET" | "POST", url: string, data?: unknown): Promise<T> {
  const response = await page.request.fetch(url, {
    method,
    data: method === "POST" ? (data ?? {}) : undefined,
  });
  expect(response.ok(), `${method} ${url}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

async function upload<T>(page: Page, url: string, body: Buffer, type: string): Promise<T> {
  const response = await page.request.post(url, { data: body, headers: { "Content-Type": type } });
  expect(response.ok(), `POST ${url}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

async function waitForJob(page: Page, jobId: string): Promise<void> {
  await expect
    .poll(
      async () =>
        (await api<{ status: string }>(page, "GET", `${HUB}/api/hub/jobs/${jobId}`)).status,
      {
        timeout: 180_000,
        intervals: [1000],
      },
    )
    .toBe("succeeded");
}

async function onboard(admin: Page, municipality: string): Promise<void> {
  const started = await api<{ job_id: string }>(
    admin,
    "POST",
    `${HUB}/api/hub/onboarding/${municipality}/base`,
  );
  await waitForJob(admin, started.job_id);
}

async function importFacilities(
  analyst: Page,
  municipality: string,
  file: string,
): Promise<Changeset> {
  const query = new URLSearchParams({ municipality, file_name: file, source: SOURCE });
  return upload<Changeset>(
    analyst,
    `${HUB}/api/hub/facility-imports?${query.toString()}`,
    demoFile(file),
    "application/octet-stream",
  );
}

async function decide(
  admin: Page,
  id: number,
  decision: "approve" | "reject",
  comment: string,
  resolutions: Record<number, "municipality" | "hub"> = {},
): Promise<void> {
  const body = decision === "approve" ? { comment, resolutions } : { comment };
  await api(admin, "POST", `${HUB}/api/hub/changesets/${String(id)}/${decision}`, body);
}

async function publish(admin: Page, version: string): Promise<void> {
  const started = await api<{ version: string; job_id: string }>(
    admin,
    "POST",
    `${HUB}/api/hub/study-areas/study-area-a/publish`,
  );
  expect(started.version).toBe(version);
  await waitForJob(admin, started.job_id);
}

/** Download a published package from the hub and import it in the municipal installation. */
async function importInMunicipality(
  hubAdmin: Page,
  muniAdmin: Page,
  version: string,
): Promise<void> {
  const download = await hubAdmin.request.get(
    `${HUB}/api/hub/study-areas/study-area-a/packages/${version}/download`,
  );
  expect(download.ok()).toBe(true);
  const preview = await upload<{ staging_id: string }>(
    muniAdmin,
    `${MUNI}/api/packages/upload`,
    await download.body(),
    "application/zip",
  );
  await api(muniAdmin, "POST", `${MUNI}/api/packages/import`, { staging_id: preview.staging_id });
}

async function draft(analyst: Page, file: string, body: Buffer): Promise<Submission> {
  const query = new URLSearchParams({ municipality: "M-A", file_name: file });
  return upload<Submission>(
    analyst,
    `${MUNI}/api/submissions/upload?${query.toString()}`,
    body,
    "application/octet-stream",
  );
}

/** Ask the municipal worker to check with the hub until the submission reaches `status`. */
async function waitForSubmission(analyst: Page, id: string, status: string): Promise<void> {
  await expect
    .poll(
      async () => {
        await api(analyst, "POST", `${MUNI}/api/submissions/sync`);
        return (await api<Submission>(analyst, "GET", `${MUNI}/api/submissions/${id}`)).status;
      },
      { timeout: 120_000, intervals: [3000] },
    )
    .toBe(status);
}

/** The hub changeset of a municipal submission (by its file name). */
async function received(admin: Page, file: string): Promise<number> {
  const list = await api<Changeset[]>(admin, "GET", `${HUB}/api/hub/changesets`);
  const found = list.find((c) => c.kind === "submission" && c.file_name === file);
  if (!found) throw new Error(`submission ${file} not in the hub`);
  return found.id;
}

test("UAT 02 screenshots", async ({ browser }) => {
  test.setTimeout(900_000);
  const hubAdmin = await newPage(browser);
  const hubAnalyst = await newPage(browser);
  const muniAdmin = await newPage(browser);
  const muniAnalyst = await newPage(browser);
  await logIn(hubAdmin, ADMIN, HUB, HUB_MAIL);
  await logIn(hubAnalyst, ANALYST, HUB, HUB_MAIL);

  // B. Sources (UAT step 5).
  await hubAdmin.goto(`${HUB}/sources`);
  await expect(hubAdmin.getByTestId("source-list").locator("tbody tr")).toHaveCount(6);
  await shot(hubAdmin, "03-sources");

  // C. Onboard M-A: the municipality page with the report of the base step (steps 8-10).
  await onboard(hubAdmin, "M-A");
  await hubAdmin.goto(`${HUB}/onboarding/M-A`);
  await expect(hubAdmin.getByTestId("base-report")).toBeVisible();
  await shot(hubAdmin, "02-municipality-base-report");

  // D. Facilities of M-A: a file with errors (step 13), rejected (14); a file with personal
  // data (15), approved (17); the update (18), approved (19).
  const errors = await importFacilities(hubAnalyst, "M-A", "facilities-M-A-errors.csv");
  await hubAnalyst.goto(`${HUB}/changesets/${String(errors.id)}`);
  await expect(hubAnalyst.getByTestId("changeset-summary")).toBeVisible();
  await shot(hubAnalyst, "05-validation-report-errors");
  await decide(hubAdmin, errors.id, "reject", "errors in the file");

  const personal = await importFacilities(hubAnalyst, "M-A", "facilities-M-A-personal.csv");
  await hubAnalyst.goto(`${HUB}/changesets/${String(personal.id)}`);
  await expect(hubAnalyst.getByTestId("changeset-summary")).toBeVisible();
  await shot(hubAnalyst, "06-validation-report-personal-data");
  await decide(hubAdmin, personal.id, "approve", "first import");

  const update = await importFacilities(hubAnalyst, "M-A", "facilities-M-A-update.csv");
  await hubAdmin.goto(`${HUB}/changesets/${String(update.id)}`);
  await expect(hubAdmin.getByTestId("changeset-summary")).toBeVisible();
  await shot(hubAdmin, "07-changeset-preview");
  await decide(hubAdmin, update.id, "approve", "");
  await hubAdmin.goto(`${HUB}/facilities/HF-000002`);
  await expect(hubAdmin.getByTestId("facility-history").locator("li")).toHaveCount(2);
  await shot(hubAdmin, "08-facility-history");

  // E. Study area A and package 1.0.0 (steps 21-22).
  await api(hubAdmin, "POST", `${HUB}/api/hub/study-areas`, {
    id: "study-area-a",
    name: "Study area A (fictional)",
    core_municipalities: ["M-A"],
  });
  await publish(hubAdmin, "1.0.0");

  // F. Neighbour M-B and its facilities: study-area-a has an update available (steps 24-26).
  await onboard(hubAdmin, "M-B");
  const b = await importFacilities(hubAnalyst, "M-B", "facilities-M-B.csv");
  await decide(hubAdmin, b.id, "approve", "");
  await hubAdmin.goto(`${HUB}/study-areas`);
  await expect(hubAdmin.getByTestId("propagation-list")).toBeVisible();
  await shot(hubAdmin, "09-study-areas-publish-propagation");

  // Package 1.1.0, then the onboarding list and the coverage matrix (steps 27-28).
  await publish(hubAdmin, "1.1.0");
  await hubAdmin.goto(`${HUB}/`);
  await expect(hubAdmin.getByTestId("onboarding-list")).toBeVisible();
  await shot(hubAdmin, "01-onboarding-list");
  await hubAdmin.goto(`${HUB}/coverage`);
  await expect(hubAdmin.getByTestId("coverage-matrix")).toBeVisible();
  await shot(hubAdmin, "04-coverage-matrix");

  // G. The municipal installation imports 1.0.0, then 1.1.0 (steps 30-33).
  await logIn(muniAdmin, ADMIN, MUNI, MUNI_MAIL);
  await importInMunicipality(hubAdmin, muniAdmin, "1.0.0");
  await importInMunicipality(hubAdmin, muniAdmin, "1.1.0");

  // I. Submissions (steps 39-42): drafts checked locally, the personal-data file sent.
  await logIn(muniAnalyst, ANALYST, MUNI, MUNI_MAIL);
  await draft(muniAnalyst, "M-A-hours-error.csv", hoursFile(",90,appointment,", ",90,visit,"));
  const text = await draft(
    muniAnalyst,
    "M-A-hours-text.csv",
    hoursFile("Mon-Fri 08:00-16:00", "Mondays to Saturdays 8-2"),
  );
  await muniAnalyst.goto(`${MUNI}/submissions/${text.id}`);
  await expect(muniAnalyst.getByTestId("changeset-summary")).toBeVisible();
  await shot(muniAnalyst, "40a-opening-hours-not-readable");
  const hours = await draft(
    muniAnalyst,
    "M-A-hours.csv",
    hoursFile("Mon-Fri 08:00-16:00", "Mo-Sa 08:00-14:00"),
  );
  await muniAnalyst.goto(`${MUNI}/submissions/${hours.id}`);
  await expect(muniAnalyst.getByTestId("changeset-summary")).toBeVisible();
  await shot(muniAnalyst, "41-submission-local-report");
  const sent = await draft(
    muniAnalyst,
    "facilities-M-A-personal.csv",
    demoFile("facilities-M-A-personal.csv"),
  );
  await api(muniAnalyst, "POST", `${MUNI}/api/submissions/${sent.id}/send`);
  await waitForSubmission(muniAnalyst, sent.id, "pending_review");

  // A change in the hub after package 1.1.0 (step 43), then the opening hours are sent (44-45).
  const edit = await api<Changeset>(hubAdmin, "POST", `${HUB}/api/hub/facilities/edits`, {
    municipality_id: "M-A",
    facility_id: "HF-000002",
    values: { operating_hours: "Mo-Fr 08:00-17:00" },
    comment: "hub correction",
  });
  await decide(hubAdmin, edit.id, "approve", "hub correction");
  await api(muniAnalyst, "POST", `${MUNI}/api/submissions/${hours.id}/send`);
  await waitForSubmission(muniAnalyst, hours.id, "pending_review");

  // The hub's Installations with both submissions received (step 46).
  await hubAdmin.goto(`${HUB}/installations`);
  await expect(hubAdmin.getByTestId("incoming").locator("tr[data-changeset]")).toHaveCount(2);
  await shot(hubAdmin, "46-hub-installations");

  // Personal-data submission rejected (47a); the opening hours with a conflict (48).
  const personalIn = await received(hubAdmin, "facilities-M-A-personal.csv");
  await api(hubAdmin, "POST", `${HUB}/api/hub/changesets/${String(personalIn)}/review`);
  await decide(hubAdmin, personalIn, "reject", "this would undo changeset 3");
  const hoursIn = await received(hubAdmin, "M-A-hours.csv");
  await api(hubAdmin, "POST", `${HUB}/api/hub/changesets/${String(hoursIn)}/review`);
  await hubAdmin.goto(`${HUB}/changesets/${String(hoursIn)}`);
  await expect(hubAdmin.getByTestId("conflict").first()).toBeVisible();
  await shot(hubAdmin, "48-hub-review-conflict");
  const detail = await api<Changeset>(
    hubAdmin,
    "GET",
    `${HUB}/api/hub/changesets/${String(hoursIn)}`,
  );
  const resolutions = Object.fromEntries(
    detail.items.filter((i) => i.conflict).map((i) => [i.item_no, "municipality" as const]),
  );
  await decide(hubAdmin, hoursIn, "approve", "thank you", resolutions);

  // Package 1.2.0 (step 49); the municipality sees the outcome (50) and the new version (51).
  await publish(hubAdmin, "1.2.0");
  await waitForSubmission(muniAnalyst, hours.id, "published");
  await waitForSubmission(muniAnalyst, sent.id, "rejected");
  await muniAnalyst.goto(`${MUNI}/submissions`);
  await expect(muniAnalyst.getByTestId("submission-list").locator("tbody tr")).toHaveCount(4);
  await shot(muniAnalyst, "50-submission-statuses");
  await muniAdmin.goto(`${MUNI}/admin`);
  await expect(muniAdmin.getByTestId("new-version")).toBeVisible();
  await shot(muniAdmin, "51-new-version-available", muniAdmin.getByTestId("hub-link"));

  expectNoEnglishLeft();
});
