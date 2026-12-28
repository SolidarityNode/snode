import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, request, test, type APIRequestContext, type Page } from "@playwright/test";

import { HUB_MAIL, MAIL, email, signIn, signedInContext } from "./signin";

// The hub stack of `make test-e2e` (DEPLOYMENT_MODE=hub) with the synthetic sources registered
// (DP-005) and the development demo users.
const HUB = process.env.E2E_HUB_URL ?? "http://127.0.0.1:8180";
const DEMO =
  process.env.E2E_HUB_DEMO ?? join(process.cwd(), "..", "data", "synthetic", "demo", "hub");
// Demo and test users sign in by email (ADR 0023): `<name>@example.invalid`.
const ADMIN = "demo-admin";
const ANALYST = "demo-analyst";
const VIEWER = "e2e-hub-viewer";

// Every hub endpoint with the lowest role allowed (as backend/tests/hub/test_api.py), checked
// here through the frontend proxy (/api), where the platform UAT once found a proxy-only bug.
const PERMISSIONS: [string, string, "viewer" | "analyst" | "admin"][] = [
  ["GET", "/hub/status", "viewer"],
  ["GET", "/hub/sources", "viewer"],
  ["POST", "/hub/sources", "admin"],
  ["GET", "/hub/coverage", "viewer"],
  ["GET", "/hub/onboarding/M-A", "viewer"],
  ["POST", "/hub/onboarding/M-ZZ/base", "admin"],
  ["POST", "/hub/onboarding/M-ZZ/status", "admin"],
  ["GET", "/hub/records/1", "viewer"],
  ["GET", "/hub/jobs/00000000-0000-0000-0000-000000000000", "viewer"],
  ["POST", "/hub/jobs/00000000-0000-0000-0000-000000000000/cancel", "admin"],
  ["GET", "/hub/facilities/template", "viewer"],
  ["GET", "/hub/facilities/export?municipality=M-A", "viewer"],
  ["GET", "/hub/facilities", "viewer"],
  ["GET", "/hub/facilities/HF-999999/history", "viewer"],
  ["POST", "/hub/facility-imports", "analyst"],
  ["POST", "/hub/facilities/edits", "analyst"],
  ["GET", "/hub/edges?municipality=M-A", "viewer"],
  ["GET", "/hub/edges/E99/history", "viewer"],
  ["POST", "/hub/edges/edits", "analyst"],
  ["GET", "/hub/changesets", "viewer"],
  ["GET", "/hub/changesets/999999", "viewer"],
  ["GET", "/hub/changesets/999999/report", "viewer"],
  ["POST", "/hub/changesets/999999/approve", "admin"],
  ["POST", "/hub/changesets/999999/reject", "admin"],
  ["GET", "/hub/study-areas", "viewer"],
  ["POST", "/hub/study-areas", "admin"],
  ["POST", "/hub/study-areas/nowhere/publish", "admin"],
  ["GET", "/hub/study-areas/nowhere/packages/9.9.9/download", "viewer"],
  ["POST", "/hub/changesets/999999/review", "admin"],
  ["POST", "/hub/submission-files", "admin"],
  ["GET", "/hub/installations", "admin"],
  ["POST", "/hub/installations", "admin"],
  ["POST", "/hub/installations/00000000-0000-0000-0000-000000000000/token", "admin"],
  ["POST", "/hub/installations/00000000-0000-0000-0000-000000000000/revoke", "admin"],
];
const ZERO = "00000000-0000-0000-0000-000000000000";
// The municipal endpoints of submissions and the hub connection (as
// backend/tests/hub/test_municipal_submissions.py), through the municipal frontend proxy.
const MUNICIPAL_PERMISSIONS: [string, string, "viewer" | "analyst" | "admin"][] = [
  ["GET", "/submissions", "analyst"],
  ["POST", "/submissions/upload?municipality=M-A&file_name=x.csv", "analyst"],
  ["POST", "/submissions/edits", "analyst"],
  ["GET", "/submissions/sync", "analyst"],
  ["POST", "/submissions/sync", "analyst"],
  ["GET", `/submissions/${ZERO}`, "analyst"],
  ["POST", `/submissions/${ZERO}/send`, "analyst"],
  ["POST", `/submissions/${ZERO}/withdraw`, "analyst"],
  ["GET", `/submissions/${ZERO}/export`, "analyst"],
  ["GET", "/hub-link", "admin"],
  ["GET", "/hub-link/pseudonyms", "admin"],
  ["POST", "/hub-link/downloads", "admin"],
  ["GET", `/hub-link/downloads/${ZERO}`, "admin"],
  ["GET", `/hub-link/downloads/${ZERO}/preview`, "admin"],
];
const MUNICIPAL_VIEWER = "e2e-viewer";
const ROLES = ["viewer", "analyst", "admin"] as const;

/** The Mailpit of a stack: the hub's, or the municipal installation's. */
function mailOf(base: string): string {
  return base === HUB ? HUB_MAIL : MAIL;
}

async function signedIn(user: string, base = HUB): Promise<APIRequestContext> {
  return signedInContext(base, mailOf(base), user);
}

async function checkPermissions(
  base: string,
  viewer: string,
  table: [string, string, "viewer" | "analyst" | "admin"][],
) {
  const admin = await signedIn(ADMIN, base);
  const created = await admin.post("users", {
    data: { email: email(viewer), name: viewer, role: "viewer" },
  });
  expect([201, 409]).toContain(created.status());
  const clients = {
    anonymous: await request.newContext({ baseURL: `${base}/api/` }),
    viewer: await signedIn(viewer, base),
    analyst: await signedIn(ANALYST, base),
    admin,
  };
  for (const [method, path, lowest] of table) {
    const url = path.slice(1);
    const anonymous = await clients.anonymous.fetch(url, {
      method,
      data: method === "POST" ? {} : undefined,
    });
    expect(anonymous.status(), `anonymous ${method} ${path}`).toBe(401);
    for (const role of ROLES) {
      const response = await clients[role].fetch(url, {
        method,
        data: method === "POST" ? {} : undefined,
      });
      if (ROLES.indexOf(role) < ROLES.indexOf(lowest)) {
        expect(response.status(), `${role} ${method} ${path}`).toBe(403);
      } else {
        expect([401, 403], `${role} ${method} ${path}`).not.toContain(response.status());
      }
    }
  }
}

test("hub permissions per role through the frontend proxy", async () => {
  await checkPermissions(HUB, VIEWER, PERMISSIONS);
  // The installation API takes only an installation token, never a session.
  const anonymous = await request.newContext({ baseURL: `${HUB}/api/` });
  expect((await anonymous.get("hub/installation/me")).status()).toBe(401);
  const admin = await signedIn(ADMIN);
  expect((await admin.get("hub/installation/me")).status()).toBe(401);
  const wrong = await request.newContext({
    baseURL: `${HUB}/api/`,
    extraHTTPHeaders: { Authorization: "Bearer sn_inst_wrong" },
  });
  expect((await wrong.get("hub/installation/me")).status()).toBe(401);
});

test("municipal submission permissions per role through the frontend proxy", async ({
  baseURL,
}) => {
  await checkPermissions(
    baseURL ?? "http://127.0.0.1:8080",
    MUNICIPAL_VIEWER,
    MUNICIPAL_PERMISSIONS,
  );
});

test("onboard, import facilities, publish, and import the package in a municipal installation", async ({
  page,
  browser,
}) => {
  test.setTimeout(240_000);
  // Hub: sign in, start onboarding of M-A and follow the job.
  await signIn(page, HUB, HUB_MAIL, ADMIN);
  await expect(page.getByRole("heading", { name: "Onboarding of municipalities" })).toBeVisible();
  await page.getByRole("button", { name: "Start onboarding of M-A" }).click();
  await page.getByRole("link", { name: "Follow its progress" }).click();
  await expect(page.getByTestId("job-status")).toHaveText("succeeded", { timeout: 90_000 });
  await page.reload();
  await expect(page.getByTestId("onboarding-status")).toContainText("base data ready");
  await expect(page.getByTestId("base-report")).toContainText("Population of M-A: 4180");

  // Facilities: upload the file with personal-data columns; they are dropped and reported.
  await page.getByRole("link", { name: "Facilities of this municipality" }).click();
  await page.getByLabel("Source of the data").fill("Synthetic municipal register");
  await page
    .getByLabel("File", { exact: true })
    .setInputFiles(join(DEMO, "imports", "facilities-M-A-personal.csv"));
  await page.getByRole("button", { name: "Check the file" }).click();
  const report = page.getByTestId("validation-report");
  await expect(report).toContainText(
    "Column contact_person looks like personal data and was dropped",
  );
  await expect(page.getByTestId("changeset-summary")).toContainText(
    "added: 3 · updated: 0 · closed: 0 · errors: 0",
  );
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByTestId("changeset-status")).toContainText("approved");
  await expect(page.getByTestId("facility-list")).toContainText("HF-000001");

  // Coverage matrix.
  await page.getByRole("link", { name: "Coverage" }).click();
  const a = page.getByTestId("coverage-matrix").locator('tr[data-municipality="M-A"]');
  await expect(a.locator('td[data-layer="facilities"]')).toContainText(
    "verified by the municipality",
  );
  await expect(a.locator('td[data-layer="transit"]')).toContainText("missing");

  // Study area and publishing.
  await page.getByRole("link", { name: "Study areas and packages" }).click();
  await page.getByLabel(/^Id/).fill("study-area-a");
  await page.getByLabel("Name", { exact: true }).fill("Study area A (fictional)");
  await page.getByLabel("Core municipalities").selectOption("M-A");
  await page.getByRole("button", { name: "Create study area" }).click();
  await page.getByRole("button", { name: "Publish 1.0.0" }).click();
  await expect(page.getByRole("link", { name: "Download 1.0.0 (.zip)" })).toBeVisible({
    timeout: 90_000,
  });

  // Correct a road edge (#188): E13 one-way for cars leaves A4 without a way back, and the study
  // area gets an update. Then open it again, so the next package holds the data of the sources.
  await page.getByRole("link", { name: "Onboarding", exact: true }).click();
  await page.getByRole("link", { name: /M-A/ }).first().click();
  await page.getByRole("link", { name: "Road network of this municipality" }).click();
  const correct = async (direction: string, difference: string, outcome: string) => {
    await page.getByLabel(/^Find by code/).fill("N-A4");
    await page.getByRole("button", { name: "E13" }).click();
    const car = page.getByRole("group", { name: "By car" });
    await car.getByLabel("Direction").selectOption(direction);
    const back = car.getByLabel("Minutes from N-A5 to N-A4");
    if (direction === "both") await back.fill("10");
    else await expect(back).toHaveCount(0);
    await page.getByRole("button", { name: "Create the changeset" }).click();
    await expect(page.getByTestId("changeset-preview")).toContainText(difference);
    await page.getByRole("button", { name: "Approve" }).click();
    await expect(page.getByTestId("changeset-status")).toContainText("approved");
    await expect(page.getByTestId("network-check")).toContainText(outcome, { timeout: 60_000 });
  };
  await correct(
    "forward",
    "car, from N-A5 to N-A4: 10 min → not passable",
    "Spatial unit A4, car: from its node N-A4 the main network can be reached, but the way back",
  );
  await expect(page.getByTestId("edge-history").getByRole("listitem")).toHaveCount(1);
  await page.getByRole("link", { name: "Study areas and packages" }).click();
  await expect(page.getByText("network_edges changed: E13").first()).toBeVisible();
  await page.goto(`${HUB}/onboarding/M-A/edges`);
  await correct(
    "both",
    "car, from N-A5 to N-A4: not passable → 10 min",
    "Connectivity check of M-A after a correction: 0 warning(s)",
  );

  // Download the archive and import it in the municipal installation (Admin screen).
  const download = await page.request.get(
    `${HUB}/api/hub/study-areas/study-area-a/packages/1.0.0/download`,
  );
  expect(download.status()).toBe(200);
  const archive = await download.body();
  expect(archive.subarray(0, 2).toString()).toBe("PK");

  const municipal = await browser.newPage();
  await signIn(municipal, "", MAIL, ADMIN);
  await municipal.getByRole("link", { name: "Admin", exact: true }).click();
  await municipal.getByLabel(/Or upload a package archive/).setInputFiles({
    name: "study-area-a-1.0.0.zip",
    mimeType: "application/zip",
    buffer: archive,
  });
  const preview = municipal.getByTestId("package-preview");
  await expect(preview).toContainText("Preview of study-area-a 1.0.0");
  await expect(preview.locator("p.error")).toHaveCount(0); // no blocking problem
  // The e2e installation holds the platform demo (demo-study-area-a): another study area,
  // so the import needs the package id typed (UAT 02, A1).
  const other = preview.getByTestId("other-study-area");
  await expect(other).toContainText("different study area than the active data");
  const confirm = municipal.getByRole("button", { name: "Confirm import" });
  await expect(confirm).toBeDisabled();
  await other.getByRole("textbox").fill("study-area-a");
  await confirm.click();
  await expect(municipal.getByTestId("import-outcome")).toContainText("it is now active");
  await expect(municipal.getByTestId("data-version")).toContainText("study-area-a 1.0.0");
  expect(readFileSync(join(DEMO, "sources", "sources.json"), "utf8")).toContain("DP-005");
});

async function logIn(page: Page, base: string, user: string) {
  await signIn(page, base, mailOf(base), user);
  await expect(page.getByRole("button", { name: "Log out" })).toBeVisible();
}

test("a municipal correction reaches the hub, is approved, published and imported", async ({
  browser,
  baseURL,
}) => {
  test.setTimeout(300_000);
  const MUNI = baseURL ?? "http://127.0.0.1:8080";
  // Municipal analyst: check the file locally, then send it.
  const analyst = await browser.newPage();
  await logIn(analyst, MUNI, ANALYST);
  await analyst.getByRole("link", { name: "Submissions" }).click();
  await analyst.getByLabel("Municipality").selectOption("M-A");
  await analyst
    .getByLabel("File", { exact: true })
    .setInputFiles(join(DEMO, "imports", "facilities-M-A-update.csv"));
  await analyst.getByRole("button", { name: "Check locally" }).click();
  await expect(analyst.getByTestId("submission-status")).toContainText("draft");
  await expect(analyst.getByTestId("changeset-summary")).toContainText(
    "added: 1 · updated: 1 · closed: 0 · errors: 0",
  );
  await analyst.getByRole("button", { name: "Send to the hub" }).click();
  await expect(analyst.getByTestId("submission-status")).toContainText(/sent|pending review/);
  const submissionUrl = analyst.url();
  await expect(async () => {
    await analyst.reload();
    await expect(analyst.getByTestId("submission-status")).toContainText("pending review", {
      timeout: 2_000,
    });
  }).toPass({ timeout: 60_000 });

  // Hub administrator: the submission arrives with its source; approve it and publish 1.1.0.
  const hub = await browser.newPage();
  await logIn(hub, HUB, ADMIN);
  await hub.getByRole("link", { name: "Installations" }).click();
  await expect(hub.getByTestId("installations")).toContainText("E2E municipal installation");
  await expect(hub.getByTestId("installations")).not.toContainText("sn_inst_");
  const incoming = hub.getByTestId("incoming").locator("tr[data-changeset]").first();
  await expect(incoming).toContainText("Submitted by municipality M-A");
  await incoming.getByRole("link").click();
  await expect(hub.getByTestId("changeset-source")).toContainText("E2E municipal installation");
  await expect(hub.getByTestId("changeset-source")).toContainText("based on package 1.0.0");
  // Reading the submission does not start its review; Start review does (no withdrawal after).
  await expect(hub.getByRole("button", { name: "Approve" })).toHaveCount(0);
  await hub.getByRole("button", { name: "Start review" }).click();
  await expect(hub.getByTestId("review-started")).toContainText("Review started by demo-admin");
  await hub.getByLabel("Comment", { exact: true }).fill("Thank you, applied.");
  await hub.getByRole("button", { name: "Approve" }).click();
  await expect(hub.getByTestId("changeset-status")).toContainText("approved");
  await hub.getByRole("link", { name: "Study areas and packages" }).click();
  await hub.getByRole("button", { name: "Publish 1.1.0" }).click();
  await expect(hub.getByRole("link", { name: "Download 1.1.0 (.zip)" })).toBeVisible({
    timeout: 90_000,
  });

  // Municipal analyst: approved and published, with the hub's comment.
  await analyst.goto(submissionUrl);
  await expect(async () => {
    await analyst.getByRole("link", { name: "← Submissions" }).click();
    await analyst.getByRole("button", { name: "Check now" }).click();
    await analyst.waitForTimeout(3_000);
    await analyst.goto(submissionUrl);
    await expect(analyst.getByTestId("submission-status")).toContainText("published in 1.1.0", {
      timeout: 2_000,
    });
  }).toPass({ timeout: 90_000 });
  await expect(analyst.getByTestId("hub-comment")).toContainText("Thank you, applied.");

  // Municipal administrator: new version available, download, preview, import.
  const admin = await browser.newPage();
  await logIn(admin, MUNI, ADMIN);
  await admin.getByRole("link", { name: "Admin", exact: true }).click();
  await expect(admin.getByTestId("hub-link-token")).toHaveText("yes");
  await expect(admin.getByTestId("new-version")).toContainText("New version available.");
  await admin.getByRole("button", { name: "Download" }).click();
  const preview = admin.getByTestId("package-preview");
  await expect(preview).toContainText("Preview of study-area-a 1.1.0", { timeout: 60_000 });
  await admin.getByRole("button", { name: "Confirm import" }).click();
  await expect(admin.getByTestId("import-outcome")).toContainText("it is now active");
  await expect(admin.getByTestId("data-version")).toContainText("study-area-a 1.1.0");

  await analyst.goto(submissionUrl);
  await expect(analyst.getByTestId("submission-status")).toContainText("imported with 1.1.0");
});
