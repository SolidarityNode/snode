import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithSession } from "../test/utils";
import { ProfilePage } from "./ProfilePage";

describe("ProfilePage", () => {
  it("shows address and role, and saves name and language", async () => {
    const updateProfile = vi.fn(() => Promise.resolve());
    renderWithSession(<ProfilePage />, { session: { updateProfile } });
    expect(screen.getByTestId("profile-email")).toHaveTextContent("analyst@example.invalid");
    expect(screen.getByText("analyst")).toBeVisible();
    expect(screen.queryByRole("textbox", { name: "E-mail address" })).not.toBeInTheDocument();
    const name = screen.getByLabelText("Name");
    await userEvent.clear(name);
    await userEvent.type(name, "Anna Analyst");
    await userEvent.selectOptions(screen.getByLabelText("Language"), "el");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(updateProfile).toHaveBeenCalledWith({ name: "Anna Analyst", language: "el" });
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
  });
});
