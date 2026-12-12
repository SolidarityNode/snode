import { mkdirSync } from "node:fs";
import { join } from "node:path";

import {
  expect,
  type Browser,
  type BrowserContextOptions,
  type Locator,
  type Page,
} from "@playwright/test";

import { signIn } from "./signin";

import el from "../src/i18n/el.json" with { type: "json" };
import en from "../src/i18n/en.json" with { type: "json" };

// Shared by the user-guide screenshot walks (e2e/*.shots.ts, `make uat-screenshots`): the UI
// language of the walk, its output folder, message lookup, pages with the language set before
// load, and screenshots that check a Greek screen for English UI text left over.
export const LANG = process.env.SHOTS_LANG === "el" ? "el" : "en";
const BASE_OUT = process.env.SHOTS_OUT ?? join(process.cwd(), "screenshots-out");
const OUT = LANG === "el" ? join(BASE_OUT, "el") : BASE_OUT;
const catalog: Record<string, string | undefined> = LANG === "el" ? el : en;
const english: Record<string, string> = en;
export const greek: Record<string, string> = el;

/** A demo or walk user, who signs in as `<name>@example.invalid` (ADR 0023). */
export type User = string;

export const ADMIN: User = "demo-admin";
export const ANALYST: User = "demo-analyst";

/** Mailpit of the stack of UAT 01 (`make uat-screenshots-01`). */
export const MAIL = process.env.SHOTS_MAIL_URL ?? "http://127.0.0.1:18225";

/** The UI text of a message key in the walk's language, with {placeholders} filled in. */
export function t(key: string, vars: Record<string, string | number> = {}): string {
  const text = catalog[key];
  if (text === undefined) throw new Error(`unknown message key ${key}`);
  return text.replace(/\{(\w+)\}/g, (_, name: string) => String(vars[name] ?? `{${name}}`));
}

// English fragments that must not appear on a Greek screen: the fixed parts (between
// placeholders) of every message whose Greek text differs. Texts written in data packages and
// sources (names, changelog) are in English in the demo data and are not checked.
const ENGLISH_FRAGMENTS = Object.entries(english)
  .filter(([key, value]) => greek[key] !== value)
  .flatMap(([, value]) => value.split(/\{\w+\}/))
  .map((fragment) => fragment.trim())
  .filter((fragment) => fragment.length >= 16 && /[a-z]{4}/.test(fragment));
const englishLeft: string[] = [];

export async function newPage(
  browser: Browser,
  options: BrowserContextOptions = {},
): Promise<Page> {
  const context = await browser.newContext({
    viewport: { width: 1400, height: 1000 },
    deviceScaleFactor: 1,
    locale: LANG === "el" ? "el-GR" : "en-GB",
    timezoneId: "UTC",
    ...options,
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
export function control(page: Page, text: string, kind: "select" | "input" | "textarea"): Locator {
  return page.getByLabel(text).and(page.locator(kind));
}

export function select(page: Page, text: string): Locator {
  return control(page, text, "select");
}

/**
 * Sign in on the installation at `base` ("" for the configured baseURL) with the code of a
 * sign-in email read from that stack's Mailpit (`mail`).
 */
export async function logIn(page: Page, user: User, base = "", mail = MAIL): Promise<void> {
  await signIn(page, base, mail, user, {
    email: t("login.email"),
    send: t("login.send"),
    code: t("login.code"),
    submit: t("login.submit"),
  });
  await expect(page.getByRole("button", { name: t("nav.logout") })).toBeVisible();
}

/** Wait until the page is quiet: no requests in flight, map layers drawn, no animation. */
async function settle(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle");
  for (const map of await page.locator(".leaflet-container").all()) {
    await expect(map.locator(".leaflet-overlay-pane path").first()).toBeAttached();
  }
  await page.waitForTimeout(500);
}

/** Full-page screenshot NN-name.png (or of one element only, when `part` is given). */
export async function shot(page: Page, name: string, part?: Locator): Promise<void> {
  await settle(page);
  mkdirSync(OUT, { recursive: true });
  const options = {
    path: join(OUT, `${name}.png`),
    animations: "disabled",
    caret: "hide",
  } as const;
  if (part) await part.screenshot(options);
  else await page.screenshot({ ...options, fullPage: true });
  await checkEnglish(page, name, part);
}

/**
 * On a Greek walk, note any English UI text on the page (or in `part`) under `name`;
 * `expectNoEnglishLeft` fails the walk at the end. Used by the screenshots and the video.
 */
export async function checkEnglish(page: Page, name: string, part?: Locator): Promise<void> {
  if (LANG !== "el") return;
  const text = await (part ?? page.locator("body")).innerText();
  for (const fragment of ENGLISH_FRAGMENTS) {
    if (text.includes(fragment)) englishLeft.push(`${name}: "${fragment}"`);
  }
}

/** Fail the walk if a Greek screen showed English UI or server text. */
export function expectNoEnglishLeft(): void {
  if (englishLeft.length > 0) {
    console.log(`English text on Greek screens:\n  ${englishLeft.join("\n  ")}`);
  }
  expect(englishLeft, "English UI text on a Greek screen").toEqual([]);
}
