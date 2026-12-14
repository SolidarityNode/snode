import { expect, test } from "@playwright/test";

import { MAIL, signIn } from "./signin";

// Demo account seeded by `make seed` in development (docs/uat/README.md).
const USER = "demo-analyst";

test("sign in, close edge E02, run and see a changed travel time", async ({ page }) => {
  const scenario = `E2E close E02 ${String(Date.now())}`;

  const response = await page.goto("/");
  // Map tiles need a Referer (OSMF tile usage policy, ADR 0007).
  expect(response?.headers()["referrer-policy"]).toBe("strict-origin-when-cross-origin");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await signIn(page, "", MAIL, USER);
  await expect(page.getByRole("heading", { name: "Study area" })).toBeVisible();

  await page.getByRole("link", { name: "Scenarios" }).click();
  await page.getByRole("link", { name: "New scenario" }).click();
  await page.getByRole("textbox", { name: "Name", exact: true }).fill(scenario);
  await page.getByText("Facilities and edges (text list)").click();
  await page.getByRole("button", { name: "Close edge E02" }).click();
  await page.getByLabel("Rationing case (OQ-24)").selectOption("uniform");
  await expect(page.getByTestId("validation-ok")).toBeVisible();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Saved as version 1.")).toBeVisible();

  await page.getByRole("button", { name: "Run this version" }).click();
  await expect(page.getByTestId("diagnostic-banner")).toBeVisible();
  await expect(page.getByTestId("run-status")).toHaveText("succeeded", { timeout: 90_000 });

  // Walking time to home care for unit A3: 30 min before, 66 min with E02 closed.
  await page
    .getByRole("combobox", { name: "Service" })
    .selectOption({ label: "Home care (synthetic)" });
  await page.getByRole("combobox", { name: "Indicator" }).selectOption("travel_time_walk_min");
  const a3 = page.getByTestId("results-table").locator('tr[data-unit="A3"]');
  await expect(a3).toContainText("66");
  await expect(a3.getByTestId("changed")).toBeVisible();
  await expect(a3.locator("td").nth(1)).toHaveText("30 min");
  await expect(a3.getByTestId("changed")).toHaveText("+36 min (worse)");
  await expect(page.getByTestId("results-summary")).toContainText("changes in 1 of the 6");

  // Results map layers: uncertainty map and data quality are off by default and toggle on.
  await expect(page.getByTestId("uncertainty-map")).toHaveCount(0);
  await page.getByRole("checkbox", { name: /^Uncertainty/ }).check();
  await expect(page.getByTestId("uncertainty-map")).toBeVisible();
  await expect(page.getByTestId("value-legend")).not.toContainText("hatched");
  await page.getByRole("checkbox", { name: /^Data quality/ }).check();
  await expect(page.getByTestId("value-legend")).toContainText("hatched");
});

test("the Paper 1 run of the current situation: all residents first, a unit split by car access", async ({
  page,
}) => {
  await page.goto("/");
  await signIn(page, "", MAIL, USER);
  await expect(page.getByRole("heading", { name: "Study area" })).toBeVisible();
  // The baseline run of the Paper 1 model, queued at import (#72).
  const runs = (await (await page.request.get("/api/runs?baseline=true")).json()) as {
    id: string;
    model_id: string;
  }[];
  const paper1 = runs.find((r) => r.model_id === "paper1-service-gap");
  expect(paper1, "the import queues a Paper 1 baseline run").toBeDefined();
  await page.goto(`/runs/${paper1?.id ?? ""}`);
  await expect(page.getByTestId("run-status")).toHaveText("succeeded", { timeout: 90_000 });
  await expect(page.getByTestId("run-model")).toContainText("paper1-service-gap");
  await expect(page.getByRole("combobox", { name: "Group" })).toHaveValue("ALL");
  await expect(page.getByText(/do not add up to those of all residents/)).toBeVisible();

  await page.getByRole("combobox", { name: "Service" }).selectOption("S-SD");
  const details = page.getByTestId("unit-details");
  await details.getByRole("combobox").selectOption("A4");
  // A4 reaches the desk only by car beyond walking T₀: its gap is in the no-car class (UAT #73).
  await expect(
    details.getByRole("row", { name: /Service gap, residents with a car/ }),
  ).toContainText(/with a car\s*0 appointments per week/);
  await expect(
    details.getByRole("row", { name: /Service gap, residents without a car/ }),
  ).toBeVisible();
});
