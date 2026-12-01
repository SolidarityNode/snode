import { defineConfig, devices } from "@playwright/test";

// User-guide screenshots (`make uat-screenshots`, issue #12): not a test suite. The walk in
// e2e/uat-01.shots.ts runs against a fresh, throw-away stack seeded with demo package 1.0.0
// (SHOTS_BASE_URL) and writes PNGs to SHOTS_OUT. `npx playwright test` with the default config
// never picks it up (it only matches *.spec.ts).
export default defineConfig({
  testDir: "e2e",
  testMatch: /\.shots\.ts$/,
  timeout: 600_000,
  expect: { timeout: 20_000 },
  retries: 0,
  workers: 1,
  reporter: [["list"]],
  use: {
    ...devices["Desktop Chrome"],
    baseURL: process.env.SHOTS_BASE_URL ?? "http://127.0.0.1:18280",
    trace: "off",
    actionTimeout: 20_000,
    navigationTimeout: 30_000,
    screenshot: "off",
    viewport: { width: 1400, height: 1000 },
    deviceScaleFactor: 1,
  },
});
