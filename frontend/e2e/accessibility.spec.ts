import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { MAIL, signIn } from "./signin";

// Interface review (#238): every screen of the municipal installation is checked with axe
// (WCAG 2.1 A and AA) in the light and the dark theme, and at phone width for horizontal
// scrolling. Demo account of `make seed` (docs/uat/README.md).
const SCREENS = [
  "/",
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
    for (const path of SCREENS) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
      const result = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        // The map is Leaflet's; its text alternative is the feature list next to it.
        .exclude(".leaflet-container")
        .analyze();
      const found = result.violations.map((v) => `${v.id} (${String(v.nodes.length)}): ${v.help}`);
      expect(found, `${path}: accessibility violations`).toEqual([]);
      const overflow = await page.evaluate<number>(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth",
      );
      expect(overflow, `${path}: horizontal scrolling`).toBeLessThanOrEqual(0);
    }
    await context.close();
  });
}
