import { expect, request, type APIRequestContext, type Page } from "@playwright/test";

// Sign-in by email (ADR 0023) in the end-to-end and screenshot walks. Every stack sends its
// sign-in emails to its own Mailpit (development mail catcher); the walks read the code there,
// through Mailpit's HTTP API, as a person reads their inbox.

/** Mailpit of the municipal installation and of the hub of `make test-e2e`. */
export const MAIL = process.env.E2E_MAIL_URL ?? "http://127.0.0.1:18025";
export const HUB_MAIL = process.env.E2E_HUB_MAIL_URL ?? "http://127.0.0.1:18125";

/** The address of a demo or test user, for example `demo-analyst@example.invalid`. */
export function email(name: string): string {
  return name.includes("@") ? name : `${name}@example.invalid`;
}

function search(mail: string, to: string): string {
  return `${mail}/api/v1/search?query=${encodeURIComponent(`to:"${to}"`)}`;
}

/** Forget earlier emails to `to`, so the next one read is the newest. */
export async function clearMail(mail: string, to: string): Promise<void> {
  await fetch(search(mail, to), { method: "DELETE" });
}

/** Wait for an email to `to` and return its text (the newest one). */
export async function mailText(mail: string, to: string): Promise<string> {
  let text = "";
  await expect
    .poll(
      async () => {
        const found = (await (await fetch(search(mail, to))).json()) as {
          messages: { ID: string }[];
        };
        const first = found.messages.at(0);
        if (!first) return false;
        const message = (await (await fetch(`${mail}/api/v1/message/${first.ID}`)).json()) as {
          Text: string;
        };
        text = message.Text;
        return true;
      },
      { message: `a sign-in e-mail to ${to}`, timeout: 20_000 },
    )
    .toBe(true);
  return text;
}

/** The 6-digit code of a sign-in email. */
export function codeOf(text: string): string {
  const found = /^\s+(\d{6})\s*$/m.exec(text);
  if (!found?.[1]) throw new Error(`no sign-in code in: ${text}`);
  return found[1];
}

/** The sign-in link of a sign-in email. */
export function linkOf(text: string): string {
  const found = /(\S+\/sign-in#\S+)/.exec(text);
  if (!found?.[1]) throw new Error(`no sign-in link in: ${text}`);
  return found[1];
}

/** Labels of the sign-in page in the language of the walk. */
export interface SignInLabels {
  email: string;
  send: string;
  code: string;
  submit: string;
}

export const ENGLISH: SignInLabels = {
  email: "E-mail address",
  send: "Send link and code",
  code: "Code from the e-mail",
  submit: "Sign in",
};

/** Sign in through the sign-in page with the code of a fresh sign-in email. */
export async function signIn(
  page: Page,
  base: string,
  mail: string,
  user: string,
  labels: SignInLabels = ENGLISH,
): Promise<void> {
  const address = email(user);
  await clearMail(mail, address);
  await page.goto(`${base}/login`);
  await page.getByLabel(labels.email, { exact: true }).fill(address);
  await page.getByRole("button", { name: labels.send }).click();
  const code = codeOf(await mailText(mail, address));
  await page.getByLabel(labels.code, { exact: true }).fill(code);
  await page.getByRole("button", { name: labels.submit, exact: true }).click();
  // Signed in when the sign-in page has moved on (it redirects after the session is set).
  await expect(page).not.toHaveURL(/\/login$/);
}

/** An API context for `base`, signed in as `user` through the frontend proxy. */
export async function signedInContext(
  base: string,
  mail: string,
  user: string,
): Promise<APIRequestContext> {
  const address = email(user);
  const context = await request.newContext({ baseURL: `${base}/api/` });
  await clearMail(mail, address);
  expect((await context.post("auth/request", { data: { email: address } })).status()).toBe(202);
  const code = codeOf(await mailText(mail, address));
  const response = await context.post("auth/code", { data: { email: address, code } });
  expect(response.status(), `${address} signs in through the proxy`).toBe(200);
  return context;
}
