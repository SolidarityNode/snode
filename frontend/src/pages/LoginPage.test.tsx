import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { renderWithSession } from "../test/utils";
import { LoginPage } from "./LoginPage";

async function askAndType(codeError: number | null) {
  const requestSignIn = vi.fn(() => Promise.resolve(0));
  const signInWithCode = vi.fn(() =>
    codeError === null
      ? Promise.resolve()
      : Promise.reject(new ApiError(codeError, "server text is not shown")),
  );
  renderWithSession(<LoginPage />, { session: { user: null, requestSignIn, signInWithCode } });
  await userEvent.type(screen.getByLabelText("E-mail address"), " someone@example.invalid ");
  await userEvent.click(screen.getByRole("button", { name: "Send link and code" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "If someone@example.invalid is registered, we sent a sign-in link and a 6-digit code",
  );
  await userEvent.type(screen.getByLabelText("Code from the e-mail"), "123456");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  return { requestSignIn, signInWithCode };
}

describe("LoginPage", () => {
  it("asks for a link and code by e-mail, then signs in with the code", async () => {
    const { requestSignIn, signInWithCode } = await askAndType(null);
    expect(requestSignIn).toHaveBeenCalledWith("someone@example.invalid");
    expect(signInWithCode).toHaveBeenCalledWith("someone@example.invalid", "123456");
    expect(screen.queryByLabelText(/password/i)).not.toBeInTheDocument();
  });

  it("shows one generic message for a wrong or expired code", async () => {
    await askAndType(401);
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong or expired code.");
  });

  it("says to wait after too many failed attempts, without naming the account", async () => {
    await askAndType(429);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Too many failed sign-in attempts. Wait a few minutes");
    expect(alert).not.toHaveTextContent("someone");
  });

  it("sends again or goes back to another address", async () => {
    const requestSignIn = vi.fn(() => Promise.resolve(0));
    renderWithSession(<LoginPage />, { session: { user: null, requestSignIn } });
    await userEvent.type(screen.getByLabelText("E-mail address"), "a@example.invalid");
    await userEvent.click(screen.getByRole("button", { name: "Send link and code" }));
    await userEvent.click(await screen.findByRole("button", { name: "Send again" }));
    expect(requestSignIn).toHaveBeenCalledTimes(2);
    await userEvent.click(screen.getByRole("button", { name: "Use another address" }));
    expect(screen.getByLabelText("E-mail address")).toHaveValue("a@example.invalid");
  });

  it("waits before Send again while the backend holds new e-mails back", async () => {
    const requestSignIn = vi.fn(() => Promise.resolve(60));
    renderWithSession(<LoginPage />, { session: { user: null, requestSignIn } });
    await userEvent.type(screen.getByLabelText("E-mail address"), "a@example.invalid");
    await userEvent.click(screen.getByRole("button", { name: "Send link and code" }));
    expect(await screen.findByRole("button", { name: "Send again" })).toBeDisabled();
    expect(screen.getByTestId("send-again-wait")).toHaveTextContent("You can ask again in 60 s.");
  });

  it("says to wait when the client address asked too often", async () => {
    const requestSignIn = vi.fn(() => Promise.reject(new ApiError(429, "x")));
    renderWithSession(<LoginPage />, { session: { user: null, requestSignIn } });
    await userEvent.type(screen.getByLabelText("E-mail address"), "a@example.invalid");
    await userEvent.click(screen.getByRole("button", { name: "Send link and code" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Too many requests for sign-in e-mails from this network address. Wait a few minutes",
    );
  });

  it("says how many minutes to wait when the server gives the time", async () => {
    const requestSignIn = vi.fn(() => Promise.reject(new ApiError(429, "x", [], 125)));
    renderWithSession(<LoginPage />, { session: { user: null, requestSignIn } });
    await userEvent.type(screen.getByLabelText("E-mail address"), "a@example.invalid");
    await userEvent.click(screen.getByRole("button", { name: "Send link and code" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Too many requests for sign-in e-mails from this network address. Try again in 3 min.",
    );
  });

  it("gives the wait of a locked address after a wrong code", async () => {
    const signInWithCode = vi.fn(() => Promise.reject(new ApiError(429, "x", [], 600)));
    renderWithSession(<LoginPage />, { session: { user: null, signInWithCode } });
    await userEvent.type(screen.getByLabelText("E-mail address"), "a@example.invalid");
    await userEvent.click(screen.getByRole("button", { name: "Send link and code" }));
    await userEvent.type(await screen.findByLabelText("Code from the e-mail"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Too many failed sign-in attempts. Try again in 10 min.",
    );
  });
});
