import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { renderWithSession } from "../test/utils";
import { SignInLinkPage } from "./SignInLinkPage";

describe("SignInLinkPage", () => {
  it("signs in only when the user presses Sign in", async () => {
    const signInWithLink = vi.fn(() => Promise.resolve());
    renderWithSession(<SignInLinkPage />, {
      path: "/sign-in#token-from-the-email-0123456789",
      route: "/sign-in",
      session: { user: null, signInWithLink },
    });
    expect(signInWithLink).not.toHaveBeenCalled(); // opening the link does nothing
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(signInWithLink).toHaveBeenCalledWith("token-from-the-email-0123456789");
  });

  it("says when the link has expired or was used, and offers a new one", async () => {
    const signInWithLink = vi.fn(() => Promise.reject(new ApiError(401, "x")));
    renderWithSession(<SignInLinkPage />, {
      path: "/sign-in#used-token-0123456789abcdef",
      route: "/sign-in",
      session: { user: null, signInWithLink },
    });
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This sign-in link has expired or was already used.",
    );
    expect(screen.getByRole("link", { name: "Ask for a new link and code" })).toHaveAttribute(
      "href",
      "/login",
    );
  });

  it("explains that the page needs the link of an e-mail", () => {
    renderWithSession(<SignInLinkPage />, {
      path: "/sign-in",
      route: "/sign-in",
      session: { user: null },
    });
    expect(screen.queryByRole("button", { name: "Sign in" })).not.toBeInTheDocument();
    expect(screen.getByText("This page needs the link from a sign-in e-mail.")).toBeVisible();
  });
});
