/// <reference lib="dom" />
/// <reference lib="dom.iterable" />
import AxeBuilder from "@axe-core/playwright";
import { expect, type Locator, type Page } from "@playwright/test";

/** The page is not wider than the window; wide tables scroll inside their own area (#352). */
export async function expectNoSidewaysScroll(page: Page, name: string): Promise<void> {
  const overflow = await page.evaluate<number>(
    "document.documentElement.scrollWidth - document.documentElement.clientWidth",
  );
  expect(overflow, `${name}: horizontal scrolling`).toBeLessThanOrEqual(0);
}

interface Box {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

/** Where the checkbox of a label and its text (all of it, and its first line) are on the screen. */
async function labelBoxes(label: Locator): Promise<{ control: Box; text: Box; line: Box }> {
  return label.evaluate((node) => {
    const plain = ({ left, right, top, bottom }: Box): Box => ({ left, right, top, bottom });
    const control = node.querySelector("input");
    const text = [...node.childNodes].findLast((n) => n.textContent?.trim());
    if (!control || !text) throw new Error("a label without a control or a text");
    const range = document.createRange();
    range.selectNodeContents(text);
    const line = range.getClientRects()[0];
    return {
      control: plain(control.getBoundingClientRect()),
      text: plain(range.getBoundingClientRect()),
      line: plain(line),
    };
  });
}

/** The checkbox is left of all its text and level with the first line of it (#357). */
export async function expectBesideText(label: Locator, name: string): Promise<void> {
  const { control, text, line } = await labelBoxes(label);
  const which = `${name}: "${(await label.textContent()) ?? ""}"`;
  expect(control.right, `${which}: the checkbox is left of the text`).toBeLessThanOrEqual(
    text.left,
  );
  const middle = (control.top + control.bottom) / 2;
  expect(middle, `${which}: level with the first line`).toBeGreaterThan(line.top);
  expect(middle, `${which}: level with the first line`).toBeLessThan(line.bottom);
}

/** Press the first line of the text of a label, not its checkbox. */
export async function pressText(label: Locator): Promise<void> {
  await label.scrollIntoViewIfNeeded();
  const { line } = await labelBoxes(label);
  await label.page().mouse.click((line.left + line.right) / 2, (line.top + line.bottom) / 2);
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
