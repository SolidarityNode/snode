import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test, type Locator, type Page } from "@playwright/test";

import {
  ANALYST,
  LANG,
  checkEnglish,
  control,
  expectNoEnglishLeft,
  logIn,
  newPage,
  select,
  t,
} from "./shots-helpers";
import { CAPTIONS, type Captions, type StepKey } from "./video-captions";

// The platform video (#143): a short story of the platform on the demo data, recorded from a
// real browser on a fresh stack (`make uat-video`). Each step has a title burned into the image
// and a subtitle cue; the cues are written as a WebVTT file with the times of the walk. The
// opening card shows the version and the release date (SHOTS_VERSION, SHOTS_RELEASED), which
// the Makefile reads from VERSION and CITATION.cff. The language is SHOTS_LANG, as in the
// screenshot walks.
const OUT = process.env.SHOTS_OUT ?? join(process.cwd(), "video-out");
const VERSION = process.env.SHOTS_VERSION ?? "0.0.0";
const RELEASED = process.env.SHOTS_RELEASED ?? "1970-01-01";
const SIZE = { width: 1280, height: 720 };
const PAUSE = 2000;

interface Cue {
  start: number;
  end: number;
  text: string;
}

// Drawn on every page of the walk, also after a navigation: the title is kept in sessionStorage.
const TITLE_SCRIPT = `
(() => {
  const draw = () => {
    const text = sessionStorage.getItem("sn-video-title");
    let el = document.getElementById("sn-video-title");
    if (!text) { if (el) el.remove(); document.documentElement.style.paddingBottom = ""; return; }
    if (!el) {
      el = document.createElement("div");
      el.id = "sn-video-title";
      el.setAttribute("aria-hidden", "true");
      Object.assign(el.style, {
        position: "fixed", left: "0", right: "0", bottom: "0", zIndex: "99999",
        padding: "14px 28px", font: "700 30px system-ui, sans-serif", color: "#fff",
        background: "rgba(29, 36, 51, 0.88)", borderTop: "4px solid #e69f00",
      });
      document.documentElement.append(el);
    }
    el.textContent = text;
    document.documentElement.style.paddingBottom = "84px";
  };
  window.__snDrawTitle = draw;
  addEventListener("DOMContentLoaded", draw);
})();
`;

async function setTitle(page: Page, title: string | null): Promise<void> {
  const value = JSON.stringify(title);
  await page.evaluate(
    `(() => { const v = ${value}; if (v === null) sessionStorage.removeItem("sn-video-title"); else sessionStorage.setItem("sn-video-title", v); window.__snDrawTitle?.(); })()`,
  );
}

/** "0.2.0" is shown as "0.2", "0.2.1" as "0.2.1". */
function shortVersion(version: string): string {
  return version.replace(/^(\d+\.\d+)\.0$/, "$1");
}

/** The opening card: logo, name, project and the version with its release date. */
async function openingCard(page: Page, card: Captions["card"]): Promise<void> {
  const { name, project } = card;
  const date = new Date(`${RELEASED}T00:00:00Z`).toLocaleDateString(
    LANG === "el" ? "el-GR" : "en-GB",
    { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" },
  );
  const line = `${card.version.replace("{version}", shortVersion(VERSION))} · ${date}`;
  const html = `
    <img src="/brand/logo.svg" alt="" width="220">
    <div style="font:700 72px system-ui,sans-serif;margin-top:16px">${name}</div>
    <div style="font:400 34px system-ui,sans-serif;margin-top:8px">${project}</div>
    <div style="font:400 28px system-ui,sans-serif;margin-top:36px;color:#c9d1e0">${line}</div>`;
  await page.evaluate(
    `(() => { const el = document.createElement("div"); el.id = "sn-video-card";
      Object.assign(el.style, { position: "fixed", inset: "0", zIndex: "100000", display: "flex",
        flexDirection: "column", alignItems: "center", justifyContent: "center",
        background: "#1d2433", color: "#fff", textAlign: "center" });
      el.innerHTML = ${JSON.stringify(html)}; document.documentElement.append(el); })()`,
  );
}

function stamp(seconds: number): string {
  const ms = Math.round(seconds * 1000);
  const pad = (n: number, width = 2) => String(n).padStart(width, "0");
  const h = Math.floor(ms / 3_600_000);
  const m = Math.floor(ms / 60_000) % 60;
  const s = Math.floor(ms / 1000) % 60;
  return `${pad(h)}:${pad(m)}:${pad(s)}.${pad(ms % 1000, 3)}`;
}

// Subtitles sit above the step title (the bottom 84 px of 720), so neither hides the other
// (#250): five lines up from the bottom, which leaves room for a cue of three lines. A position
// in per cent (line:86%) stops browsers from wrapping the cue, so it is cut at the edges.
const CUE_SETTINGS = "line:-5";

function vtt(cues: Cue[]): string {
  const body = cues
    .map(
      (c, i) =>
        `${String(i + 1)}\n${stamp(c.start)} --> ${stamp(c.end)} ${CUE_SETTINGS}\n${c.text}\n`,
    )
    .join("\n");
  return `WEBVTT\n\n${body}`;
}

// Smooth scrolling by hand: the browser's own smooth scroll does not run in a headless recording.
const ANIMATE_SCROLL = `(to) => new Promise((resolve) => {
  const from = window.scrollY;
  const start = performance.now();
  const duration = 700;
  const frame = (now) => {
    const p = Math.min(1, (now - start) / duration);
    const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
    window.scrollTo(0, from + (to - from) * eased);
    if (p < 1) requestAnimationFrame(frame); else resolve(undefined);
  };
  requestAnimationFrame(frame);
})`;

async function scrollTo(page: Page, top: number): Promise<void> {
  await page.evaluate(`(${ANIMATE_SCROLL})(${String(top)})`);
}

/** Scroll smoothly so that `target` is near the top of the picture, then give time to read. */
async function lookAt(target: Locator, seconds = 3.5): Promise<void> {
  const page = target.page();
  const box = await target.boundingBox();
  if (!box) throw new Error("nothing to look at");
  const scrolled = Number(await page.evaluate("window.scrollY"));
  await scrollTo(page, Math.max(0, box.y + scrolled - 90));
  await page.waitForTimeout(seconds * 1000);
}

/**
 * Click unit A3 on the `index`-th map of the page. The units are the map's first layer, in the
 * order of the package (A1 … A6, B1, B2), so A3 is the third interactive shape.
 */
async function clickUnitA3(page: Page, index: number): Promise<void> {
  const map = page.locator(".leaflet-container").nth(index);
  const box = await map.locator("path.leaflet-interactive").nth(2).boundingBox();
  if (!box) throw new Error("unit A3 is not on the map");
  // A point inside the square, away from its centre where the roads meet at the unit's node.
  await page.mouse.click(box.x + box.width * 0.3, box.y + box.height * 0.3);
}

async function show(page: Page, indicator: string): Promise<void> {
  await select(page, t("results.group")).selectOption("G-OLD");
  await select(page, t("results.service")).selectOption("S-HC");
  await select(page, t("results.indicator")).selectOption(indicator);
}

test("UAT 01 video", async ({ browser }) => {
  const captions = CAPTIONS[LANG];
  mkdirSync(OUT, { recursive: true });
  const page = await newPage(browser, { viewport: SIZE, recordVideo: { dir: OUT, size: SIZE } });
  const started = Date.now();
  const now = () => (Date.now() - started) / 1000;
  const starts: { at: number; text: string }[] = [];
  await page.addInitScript({ content: TITLE_SCRIPT });

  async function step(key: StepKey, body: () => Promise<void>): Promise<void> {
    const caption = captions.steps[key];
    await setTitle(page, caption.title);
    starts.push({ at: now(), text: caption.text });
    await body();
    // A Greek video shows no English UI text (#250); the step's title and subtitle are ours.
    await checkEnglish(page, `video ${key}`);
    await page.waitForTimeout(PAUSE);
  }

  // Opening card, a few seconds, on the sign-in page behind it.
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: t("login.title") })).toBeVisible();
  await checkEnglish(page, "video login");
  await openingCard(page, captions.card);
  await page.waitForTimeout(4500);
  await page.evaluate(`document.getElementById("sn-video-card")?.remove()`);

  await step("sign_in", async () => {
    await page.waitForTimeout(PAUSE);
    await logIn(page, ANALYST);
    await expect(page.getByRole("heading", { name: t("study.title") })).toBeVisible();
  });

  await step("study_area", async () => {
    await expect(
      page.locator(".leaflet-container .leaflet-overlay-pane path").first(),
    ).toBeAttached();
    await page.waitForTimeout(2500);
    // Click unit A3: its details open next to the map.
    await clickUnitA3(page, 0);
    await page.waitForTimeout(4500);
  });

  await step("find", async () => {
    await page.getByRole("link", { name: t("nav.find_service") }).click();
    await expect(page.getByRole("heading", { name: t("find.title") })).toBeVisible();
    await page.waitForTimeout(PAUSE);
    await select(page, t("results.service")).selectOption("S-HC");
    // The starting place, chosen where it can be seen (focus ring on the list).
    await select(page, t("find.start")).focus();
    await page.waitForTimeout(1200);
    await select(page, t("find.start")).selectOption("A3");
    await page.waitForTimeout(1500);
    await select(page, t("find.day")).selectOption("mo");
    await control(page, t("find.time"), "input").fill("10:00");
    await expect(page.getByTestId("find-summary")).toContainText(t("find.suggested"));
    await page.waitForTimeout(4000);
    await lookAt(page.locator(".leaflet-container").first(), 4);
    // The nearest facility closes at 20:00: in the evening another one is suggested.
    await scrollTo(page, 0);
    await page.waitForTimeout(1200);
    await control(page, t("find.time"), "input").fill("20:30");
    await expect(page.getByTestId("find-summary")).toContainText(t("find.suggested"));
    await page.waitForTimeout(4500);
    await lookAt(page.locator(".leaflet-container").first(), 4);
    await lookAt(page.getByTestId("find-list"), 5);
  });

  await step("scenario", async () => {
    await page.getByRole("link", { name: t("nav.scenarios") }).click();
    await page.getByRole("link", { name: t("scenarios.new") }).click();
    await page
      .getByRole("textbox", { name: t("editor.name"), exact: true })
      .pressSequentially(captions.scenario_name, { delay: 70 });
    await page.getByText(t("editor.facilities_and_edges")).click();
    await page.getByRole("button", { name: t("editor.close_edge", { id: "E02" }) }).click();
    await select(page, t("editor.rationing")).selectOption("uniform");
    await expect(page.getByTestId("validation-ok")).toBeVisible();
    await lookAt(page.getByTestId("validation-ok"), 4);
    await page.getByRole("button", { name: t("editor.save"), exact: true }).click();
    await expect(page.getByText(t("editor.saved", { version: 1 }))).toBeVisible();
    await page.waitForTimeout(3000);
  });

  await step("run", async () => {
    await page.getByRole("button", { name: t("editor.run") }).click();
    await expect(page.getByTestId("run-status")).toBeVisible();
    await expect(page.getByTestId("run-status")).toHaveText(t("status.succeeded"), {
      timeout: 120_000,
    });
    // The scenario runs with Paper 1 (#78); the travel times are in its companion run.
    await page.getByRole("link", { name: t("run.travel_times_link") }).click();
    await expect(page.getByTestId("run-status")).toHaveText(t("status.succeeded"), {
      timeout: 120_000,
    });
    await page.waitForTimeout(3000);
  });

  await step("results", async () => {
    await show(page, "travel_time_walk_min");
    await expect(page.getByTestId("results-table").locator('tr[data-unit="A3"]')).toContainText(
      "66",
    );
    await lookAt(page.getByTestId("results-table"), 6);
    // Click A3 on the map: its nearest facility and quickest route, in yellow (#254).
    await lookAt(page.locator(".leaflet-container").first(), 2);
    await clickUnitA3(page, 0);
    await expect(page.getByTestId("route-sentence")).toContainText("66");
    await page.waitForTimeout(4000);
    await lookAt(page.getByTestId("unit-route"), 5);
    await lookAt(page.getByTestId("value-legend"), 5);
  });

  await step("compare", async () => {
    await page.getByRole("link", { name: t("run.compare_baseline") }).click();
    await expect(page.getByRole("heading", { name: t("compare.title") })).toBeVisible();
    await show(page, "travel_time_walk_min");
    await expect(page.getByTestId("compare-table")).toBeVisible();
    // A3 on map B (the current situation, light blue), then on map A (the scenario, orange):
    // the route changes because the scenario closes road E02 (#254).
    await lookAt(page.locator(".leaflet-container").first(), 2);
    await clickUnitA3(page, 1);
    await expect(page.getByTestId("route-sentence")).toContainText("66");
    await page.waitForTimeout(4500);
    await clickUnitA3(page, 0);
    await page.waitForTimeout(4500);
    await lookAt(page.getByTestId("unit-route"), 6);
    await lookAt(page.getByTestId("shared-legend"), 5);
    await lookAt(page.getByTestId("compare-table"), 7);
  });

  const end = now();
  // A subtitle stays on screen to the end of its step (the next one starts 0.2 s later).
  const cues: Cue[] = starts.map((s, i) => ({
    start: s.at,
    end: (starts[i + 1]?.at ?? end) - 0.2,
    text: s.text,
  }));
  const video = page.video();
  await page.context().close();
  await video?.saveAs(join(OUT, `walkthrough-${LANG}.raw.webm`));
  writeFileSync(join(OUT, `walkthrough-${LANG}.vtt`), vtt(cues));
  expectNoEnglishLeft();
});
