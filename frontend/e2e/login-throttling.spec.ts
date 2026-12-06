import { expect, test } from "@playwright/test";

import { MAIL, clearMail, email, linkOf, mailText, signIn } from "./signin";

// UAT step 4a through the frontend proxy (nginx → backend), as a browser reaches it (ADR 0015,
// ADR 0023). Behind rootless Podman nginx cannot see browser addresses; the backend then counts
// e-mail addresses only. Where addresses are visible, refused (429) tries are not counted, so the
// address stays far below its limit. Either way one address's wrong codes never block another.

test("wrong codes for one address do not block another (UAT 4a)", async ({ page, request }) => {
  const statuses: number[] = [];
  for (let i = 0; i < 6; i++) {
    const response = await request.post("/api/auth/code", {
      // A client-chosen address must be ignored (nginx overwrites it).
      headers: { "X-Real-IP": `198.51.100.${String(i)}`, "X-Forwarded-For": "198.51.100.200" },
      data: { email: "uat-nobody@example.invalid", code: "000000" },
    });
    statuses.push(response.status());
  }
  expect(statuses[0]).toBe(401);
  expect(statuses.slice(1)).toEqual([429, 429, 429, 429, 429]); // delayed after the first failure
  const refused = await request.post("/api/auth/code", {
    data: { email: "uat-nobody@example.invalid", code: "000000" },
  });
  expect(await refused.json()).toEqual({
    detail: "too many failed sign-in attempts; try again later",
  });

  // Another account (the platform test signs in as demo-analyst at the same time).
  await signIn(page, "", MAIL, "demo-admin");
  await expect(page.getByRole("heading", { name: "Study area" })).toBeVisible();
});

test("the e-mail's link opens a page that signs in only on Sign in, once", async ({
  page,
  request,
}) => {
  const address = email("demo-admin");
  await clearMail(MAIL, address);
  // The same answer for a registered and an unknown address.
  const known = await request.post("/api/auth/request", { data: { email: address } });
  const unknown = await request.post("/api/auth/request", {
    data: { email: "nobody@example.invalid" },
  });
  expect(known.status()).toBe(202);
  expect(await unknown.json()).toEqual(await known.json());
  const link = linkOf(await mailText(MAIL, address));
  expect(new URL(link).pathname).toBe("/sign-in");

  await page.goto(link);
  await expect(page.getByText("Press Sign in to continue.")).toBeVisible();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Study area" })).toBeVisible();

  const again = await page.context().browser()?.newPage();
  expect(again).toBeDefined();
  if (!again) return;
  await again.goto(link);
  await again.getByRole("button", { name: "Sign in" }).click();
  await expect(again.getByRole("alert")).toContainText("has expired or was already used");
});
