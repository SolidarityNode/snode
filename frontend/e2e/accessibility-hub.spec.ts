import { test } from "@playwright/test";

import { checkScreens } from "./axe";
import { HUB_MAIL, signIn } from "./signin";

// Interface review (#246): every screen of the hub, light and dark, at phone width. Runs after
// the hub onboarding test, so the screens show data, and signs in as demo-admin on the hub.
const HUB = process.env.E2E_HUB_URL ?? "http://127.0.0.1:8180";
const SCREENS = [
  "/",
  "/onboarding/M-A",
  "/onboarding/M-A/edges?edge=E13",
  "/sources",
  "/coverage",
  "/facilities",
  "/study-areas",
  "/installations",
  "/admin",
  "/profile",
];

for (const scheme of ["light", "dark"] as const) {
  test(`every hub screen passes axe and fits a phone, ${scheme} theme`, async ({ browser }) => {
    const context = await browser.newContext({
      baseURL: HUB,
      colorScheme: scheme,
      viewport: { width: 390, height: 800 },
    });
    const page = await context.newPage();
    await signIn(page, HUB, HUB_MAIL, "demo-admin");
    await checkScreens(page, SCREENS);
    await context.close();
  });
}
