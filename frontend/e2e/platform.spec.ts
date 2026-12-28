import { expect, test } from "@playwright/test";

import { MAIL, signIn } from "./signin";

// Demo account seeded by `make seed` in development (docs/uat/README.md).
const USER = "demo-analyst";

test("sign in, close edge E02, run and see a changed travel time in the companion run", async ({
  page,
}) => {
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
  // The scenario runs with the Paper 1 model (#78); its travel times are in a companion run of
  // the diagnostic model, linked from the run page.
  await expect(page.getByTestId("run-status")).toHaveText("succeeded", { timeout: 90_000 });
  await expect(page.getByTestId("diagnostic-banner")).toHaveCount(0);
  await page.getByRole("link", { name: "Open the travel times" }).click();
  await expect(page.getByTestId("diagnostic-banner")).toBeVisible();
  await expect(page.getByTestId("run-status")).toHaveText("succeeded", { timeout: 90_000 });

  // Walking time to home care for unit A3: 30.28 min before, 66.55 min with E02 closed
  // (the way there, with the slope of each road; OQ-36).
  await page
    .getByRole("combobox", { name: "Service" })
    .selectOption({ label: "Home care (synthetic)" });
  await page.getByRole("combobox", { name: "Indicator" }).selectOption("travel_time_walk_min");
  const a3 = page.getByTestId("results-table").locator('tr[data-unit="A3"]');
  await expect(a3).toContainText("66.55");
  await expect(a3.getByTestId("changed")).toBeVisible();
  await expect(a3.locator("td").nth(1)).toHaveText("30.28 min");
  await expect(a3.getByTestId("changed")).toHaveText("+36.27 min (worse)");
  await expect(page.getByTestId("results-summary")).toContainText("changes in 1 of the 6");

  // Results map layers: uncertainty map and data quality are off by default and toggle on.
  await expect(page.getByTestId("uncertainty-map")).toHaveCount(0);
  await page.getByRole("checkbox", { name: /^Uncertainty/ }).check();
  await expect(page.getByTestId("uncertainty-map")).toBeVisible();
  await expect(page.getByTestId("value-legend")).not.toContainText("hatched");
  await page.getByRole("checkbox", { name: /^Data quality/ }).check();
  await expect(page.getByTestId("value-legend")).toContainText("hatched");

  // Save and run (#187): one click saves version 2 and opens its run. Only the description
  // changed, so that is the run of version 1 (#118). In this test because each sign-in of
  // demo-analyst counts towards the hourly limit of sign-in e-mails.
  await page.getByRole("link", { name: "Scenarios" }).click();
  await page.getByRole("link", { name: scenario, exact: true }).click();
  const saveAndRun = page.getByRole("button", { name: "Save and run" });
  await expect(page.getByTestId("validation-ok")).toBeVisible();
  await expect(saveAndRun).toBeDisabled();
  // Preview (#157): the numbers of a run on the same screen, with nothing saved. The edge closed by
  // the scenario takes A3 further from the facilities.
  await page.getByRole("button", { name: "Preview", exact: true }).click();
  await expect(page.getByTestId("preview-label")).toContainText("A report or a decision needs");
  await expect(page.getByTestId("preview-draws")).toContainText("draws", { timeout: 90_000 });
  const previewed = page.getByTestId("results-table").locator('tr[data-unit="A3"]');
  await expect(previewed.getByTestId("scenario-value")).toContainText("most likely");
  await expect(previewed.getByTestId("changed")).toContainText("(worse)");
  const value = (await previewed.getByTestId("scenario-value").textContent()) ?? "";
  // The difference is taken draw by draw, with its range; the run gives the same (#43).
  await expect(previewed.getByTestId("changed")).toContainText("most likely between");
  const difference = (await previewed.getByTestId("changed").textContent()) ?? "";
  await expect(page.getByTestId("preview-outdated")).toHaveCount(0);
  await page.getByRole("textbox", { name: "Description" }).fill("second version");
  await saveAndRun.click();
  await expect(page.getByTestId("reused-note")).toContainText("Same content as version 1; reused.");
  await expect(page.getByText(`${scenario} (v1)`)).toBeVisible();
  await expect(page.getByTestId("run-status")).toHaveText("succeeded");
  const run = page.getByTestId("results-table").locator('tr[data-unit="A3"]');
  await expect(run.getByTestId("scenario-value")).toHaveText(value);
  await expect(run.getByTestId("changed")).toHaveText(difference);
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
  // The uncertainty map of the gap ratio and the municipality's totals (#83; UAT 01, 14e3, 14e5).
  await page.getByRole("checkbox", { name: /^Uncertainty/ }).check();
  await expect(page.getByTestId("uncertainty-words")).toContainText("Widest range: Unit A4");
  await expect(page.getByTestId("totals-table")).toContainText("Estimated demand");
  await page.getByRole("checkbox", { name: /^Uncertainty/ }).uncheck();

  await page.getByRole("combobox", { name: "Service" }).selectOption("S-SD");
  const details = page.getByTestId("unit-details");
  await details.getByRole("combobox").selectOption("A4");
  // A4 reaches no desk on foot within the walking T₀, so its residents without a car have a gap
  // in every draw; with a car (traffic and parking, #204) some draws reach a desk in time, so
  // that range starts at 0 (UAT #73, step 14e).
  await expect(
    details.getByRole("row", { name: /Service gap, residents with a car/ }),
  ).toContainText(/most likely 0–/);
  await expect(
    details.getByRole("row", { name: /Service gap, residents without a car/ }),
  ).not.toContainText(/most likely 0–/);
  // Why its service gap is high, and the area's what-if guide (#90; UAT 01, steps 14e1a–14e1c).
  await expect(details.getByTestId("why-standing")).toContainText("low access without a car");
  await expect(details.getByTestId("why-depends")).toContainText("how large the demand really is");
  const guide = page.getByTestId("what-if");
  await guide.getByRole("combobox", { name: "Cause to change" }).selectOption("capacity_in_reach");
  await guide.getByRole("radio", { name: "high" }).check();
  await expect(guide.getByTestId("whatif-sentence")).toContainText("would fall from 35 % to");

  // Find a service reads the coverage of that run (#241): from A6 by car, F2 is the nearest desk
  // and F1, 5.2 minutes further, is less burdened (UAT 01, step 13c).
  await page.goto("/find-service");
  const summary = page.getByTestId("find-summary");
  const choice = page.locator("fieldset.selectors select");
  await choice.nth(0).selectOption("S-SD");
  await choice.nth(1).selectOption("A6");
  await choice.nth(2).selectOption("car");
  await choice.nth(3).selectOption("mo");
  await page.getByLabel("Time").fill("10:00");
  await page.getByLabel("Minutes I accept to go further").fill("3");
  await expect(summary).toContainText("Suggested: Service desk 2");
  await page.getByLabel("Minutes I accept to go further").fill("10");
  await expect(summary).toContainText("Suggested: Community centre 1");
  await expect(summary).toContainText("less burdened than the nearest");
  await expect(summary).toContainText("an estimate for a typical week");
});
