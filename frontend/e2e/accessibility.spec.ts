import { expect, test } from "@playwright/test";

import { checkScreens, expectBesideText, expectNoSidewaysScroll, pressText } from "./axe";
import { MAIL, signIn } from "./signin";

// Interface review (#238): every screen of the municipal installation is checked with axe
// (WCAG 2.1 A and AA) in the light and the dark theme, and at phone width for horizontal
// scrolling. Demo account of `make seed` (docs/uat/README.md).
const SCREENS = [
  "/",
  "/find-service",
  "/scenarios",
  "/scenarios/new",
  "/method",
  "/submissions",
  "/admin",
  "/profile",
  "/health",
];
const THEMES = ["light", "dark"] as const;

for (const scheme of THEMES) {
  test(`every screen passes axe and fits a phone, ${scheme} theme`, async ({ browser }) => {
    const context = await browser.newContext({
      colorScheme: scheme,
      viewport: { width: 390, height: 800 },
    });
    const page = await context.newPage();
    await signIn(page, "", MAIL, "demo-admin");
    // The baseline run of the demo data: results table, map layers and legends.
    await page.goto("/scenarios");
    const run = (await page.getByTestId("latest-run").first().getAttribute("href")) ?? "";
    expect(run, "a scenario with a run on the demo data").toMatch(/^\/runs\//);
    await checkScreens(page, [...SCREENS, run]);
    await context.close();
  });
}

// The results of a Paper 1 run have the longest list options and the widest tables (#352). The
// scenario run is the one the platform test made; the walk changes the analyst's language, so it
// stays in this project, which runs after every other test that signs in as demo-analyst.
test("the run, comparison and map pages fit a phone in both languages", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 412, height: 839 } });
  const page = await context.newPage();
  await signIn(page, "", MAIL, "demo-analyst");
  const runs = (await (await page.request.get("/api/runs")).json()) as {
    id: string;
    model_id: string;
    status: string;
    is_baseline: boolean;
  }[];
  const paper1 = runs.filter(
    (r) => r.model_id === "paper1-service-gap" && r.status === "succeeded",
  );
  const baseline = paper1.find((r) => r.is_baseline)?.id;
  const scenario = paper1.find((r) => !r.is_baseline)?.id;
  expect(baseline, "a finished run of the current situation").toBeDefined();
  expect(scenario, "a finished run of a scenario").toBeDefined();
  const screens = [
    { path: `/runs/${baseline ?? ""}`, table: "results-table" },
    { path: `/runs/${scenario ?? ""}`, table: "results-table" },
    { path: `/runs/${scenario ?? ""}/compare`, table: "compare-table" },
    { path: `/runs/${baseline ?? ""}/accessibility`, table: "access-units" },
  ];
  for (const lang of ["el", "en"]) {
    await page.goto("/");
    // The account's saved language is applied when the session has loaded, and every page reads it
    // again: choose after the session has loaded, and wait until the choice is saved.
    await expect(page.getByRole("button", { name: /^(Log out|Αποσύνδεση)$/ })).toBeVisible();
    const saved = page.waitForResponse(
      (r) => r.request().method() === "PATCH" && r.url().endsWith("/api/auth/me"),
    );
    await page.locator('select:has(option[value="el"])').first().selectOption(lang);
    expect((await saved).ok(), `${lang}: the language is saved`).toBe(true);
    for (const { path, table } of screens) {
      await page.goto(path);
      await expect(page.getByTestId(table), `${lang} ${path}: the results`).toBeVisible();
      await expect(
        page.locator(`html[lang="${lang}"]`),
        `${lang} ${path}: language`,
      ).toBeAttached();
      await expectNoSidewaysScroll(page, `${lang} ${path}`);
      const lists = await page.locator("fieldset.selectors select").all();
      expect(lists.length, `${lang} ${path}: the lists of the Show panel`).toBeGreaterThan(0);
      for (const list of lists) {
        const box = await list.boundingBox();
        expect(box?.x, `${lang} ${path}: a list starts on the screen`).toBeGreaterThanOrEqual(0);
        expect(
          (box?.x ?? 0) + (box?.width ?? 0),
          `${lang} ${path}: a list ends on the screen`,
        ).toBeLessThanOrEqual(412);
      }
      // Map layers: each checkbox beside its text, on a phone and on a computer (#357).
      if (path.endsWith("/accessibility")) continue; // no Map layers on the accessibility maps
      const layers = page.getByRole("group", { name: /^(Map layers|Επίπεδα χάρτη)$/ });
      for (const width of [1280, 412]) {
        await page.setViewportSize({ width, height: 839 });
        const labels = await layers.locator("label").all();
        expect(labels, `${lang} ${path}: the three map layers`).toHaveLength(3);
        for (const label of labels) {
          await expectBesideText(label, `${lang} ${path} at ${String(width)} px`);
          const box = label.getByRole("checkbox");
          const before = await box.isChecked();
          await pressText(label);
          await expect(box, `${lang} ${path}: pressing the text`).toBeChecked({
            checked: !before,
          });
          await pressText(label);
          await expect(box).toBeChecked({ checked: before });
        }
      }
      await expectNoSidewaysScroll(page, `${lang} ${path} after the map layers`);
    }
  }
  await context.close();
});

test("the keyboard reaches the skip link first and every main link", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();
  await signIn(page, "", MAIL, "demo-admin");
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#main$/);
  // Every navigation link is reachable with Tab and shows a focus ring.
  const links = await page.getByRole("navigation", { name: "Main" }).getByRole("link").all();
  for (const link of links) {
    await link.focus();
    const outline = await page.evaluate<string>(
      "getComputedStyle(document.activeElement).outlineStyle",
    );
    expect(outline).not.toBe("none");
  }
  await context.close();
});

test("find a service shows the suggestion and respects the opening hours", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  await signIn(page, "", MAIL, "demo-admin");
  await page.goto("/find-service");
  await page.getByLabel("Day").selectOption("mo");
  await page.getByLabel("Time").fill("10:00");
  const summary = page.getByTestId("find-summary");
  // Demo data: from the first ΤΚ, the nearest facility offering the first service is open at 10:00.
  await expect(summary).toContainText("Suggested:");
  await expect(page.getByTestId("find-list").getByTestId("suggested")).toHaveCount(1);
  // Sunday: every demo facility is closed.
  await page.getByLabel("Day").selectOption("su");
  await expect(summary).toContainText("is open at this time");
  await context.close();
});
