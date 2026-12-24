#!/usr/bin/env node
// Open a page of the application of `make local-up` in Chromium, signed in as a demo user, and
// report its width and errors, with a screenshot. For checks by hand or by a coding agent; the
// automatic end-to-end tests are in frontend/e2e.
//
//   node scripts/browser-look.cjs /scenarios --lang el --phone --out scenarios.png
//
// For a walk with clicks, use it as a module:
//   const { open } = require("./scripts/browser-look.cjs");
//   const { page, errors, close } = await open({ lang: "en", phone: false });
"use strict";
const path = require("node:path");

const WEB = `http://127.0.0.1:${process.env.LOCAL_FRONTEND_PORT ?? 5173}`;
const MAIL = `http://127.0.0.1:${process.env.LOCAL_MAILPIT_PORT ?? 8025}`;

function playwright() {
  for (const name of [
    path.join(__dirname, "../frontend/node_modules/@playwright/test"),
    "playwright",
  ]) {
    try {
      const found = require(name);
      if (require("node:fs").existsSync(found.chromium.executablePath())) return found;
    } catch {
      // try the next one
    }
  }
  throw new Error("Chromium for Playwright not found: run make e2e-setup");
}

/** Sign in with the code of a fresh sign-in e-mail, read from Mailpit. */
async function signIn(context, user) {
  const email = `${user}@example.invalid`;
  const search = `${MAIL}/api/v1/search?query=${encodeURIComponent(`to:"${email}"`)}`;
  await fetch(search, { method: "DELETE" });
  const asked = await context.request.post(`${WEB}/api/auth/request`, { data: { email } });
  if (asked.status() !== 202) throw new Error(`sign-in request: HTTP ${asked.status()}`);
  for (let i = 0; i < 80; i += 1) {
    const { messages } = await (await fetch(search)).json();
    if (messages.length > 0) {
      const mail = await (await fetch(`${MAIL}/api/v1/message/${messages[0].ID}`)).json();
      const code = /^\s+(\d{6})\s*$/m.exec(mail.Text)?.[1];
      const done = await context.request.post(`${WEB}/api/auth/code`, { data: { email, code } });
      if (done.status() !== 200) throw new Error(`sign-in code: HTTP ${done.status()}`);
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`no sign-in e-mail to ${email}`);
}

/** A signed-in page in the given language ("en" or "el"), at desktop or phone size. */
async function open({ user = "demo-analyst", lang = "en", phone = false } = {}) {
  const { chromium, devices } = playwright();
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext(
      phone ? devices["Pixel 7"] : { viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 },
    );
    await signIn(context, user);
    const page = await context.newPage();
    const errors = [];
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(WEB);
    // The account remembers its language, so set it every time.
    await page.locator('select:has(option[value="el"])').first().selectOption(lang);
    await page.locator(`html[lang="${lang}"]`).waitFor({ state: "attached" });
    await page.waitForLoadState("networkidle");
    return { page, errors, base: WEB, close: () => browser.close() };
  } catch (error) {
    await browser.close();
    throw error;
  }
}

async function main(args) {
  const { values, positionals } = require("node:util").parseArgs({
    args,
    allowPositionals: true,
    options: {
      lang: { type: "string", default: "en" },
      user: { type: "string", default: "demo-analyst" },
      out: { type: "string" },
      phone: { type: "boolean", default: false },
    },
  });
  const { page, errors, close } = await open(values);
  try {
    await page.goto(WEB + (positionals[0] ?? "/"));
    await page.waitForLoadState("networkidle");
    const size = await page.evaluate(() => ({
      page: document.documentElement.scrollWidth,
      screen: window.screen.width,
    }));
    console.log(`${await page.title()} | ${page.url()}`);
    if (values.phone)
      console.log(
        `page width ${size.page} px on a ${size.screen} px screen` +
          (size.page > size.screen ? ": WIDER than the screen" : ""),
      );
    console.log(errors.length ? `errors:\n  ${errors.join("\n  ")}` : "no errors in the console");
    if (values.out) {
      await page.screenshot({ path: values.out, fullPage: true });
      console.log(`screenshot: ${values.out}`);
    }
  } finally {
    await close();
  }
}

module.exports = { open };
if (require.main === module)
  main(process.argv.slice(2)).catch((error) => {
    console.error(error.message);
    process.exit(1);
  });
