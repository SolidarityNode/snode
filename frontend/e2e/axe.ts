import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

/** The page is not wider than the window; wide tables scroll inside their own area (#352). */
export async function expectNoSidewaysScroll(page: Page, name: string): Promise<void> {
  const overflow = await page.evaluate<number>(
    "document.documentElement.scrollWidth - document.documentElement.clientWidth",
  );
  expect(overflow, `${name}: horizontal scrolling`).toBeLessThanOrEqual(0);
}

/**
 * Interface review (#238, #246): open each screen and check it with axe (WCAG 2.1 A and AA,
 * including contrast) and for horizontal scrolling. The caller sets the colour scheme and the
 * viewport of the page's context.
 */
export async function checkScreens(page: Page, paths: string[]): Promise<void> {
  for (const path of paths) {
    await page.goto(path);
    await expect(
      page.getByRole("heading", { level: 2 }).first(),
      `${path}: the screen shows its heading`,
    ).toBeVisible({ timeout: 20_000 });
    const result = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      // The map is Leaflet's; its text alternative is the feature list next to it.
      .exclude(".leaflet-container")
      .analyze();
    const found = result.violations.map((v) => `${v.id} (${String(v.nodes.length)}): ${v.help}`);
    expect(found, `${path}: accessibility violations`).toEqual([]);
    await expectNoSidewaysScroll(page, path);
  }
}
