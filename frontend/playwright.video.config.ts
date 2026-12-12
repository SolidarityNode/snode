import { defineConfig, devices } from "@playwright/test";

// The platform video (`make uat-video`, issue #143): not a test suite. The walk in
// e2e/uat-01.video.ts runs against a fresh, throw-away stack seeded with demo package 1.0.0
// (SHOTS_BASE_URL), records the browser and writes the raw video and its WebVTT file to
// SHOTS_OUT. The default config never picks it up (it only matches *.spec.ts).
export default defineConfig({
  testDir: "e2e",
  testMatch: /\.video\.ts$/,
  timeout: 900_000,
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
  },
});
