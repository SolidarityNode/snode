import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { jsonResponse, renderWithSession, stubApi } from "../../test/utils";
import { HubSourcesPage } from "./HubSourcesPage";

const ADMIN = {
  id: 1,
  name: "admin",
  email: "admin@example.invalid",
  role: "admin" as const,
  active: true,
  language: null,
};

describe("sources of the hub", () => {
  it("shows what an accepted source lacks after it is registered (#309)", async () => {
    const { fetchMock } = stubApi({ "GET /hub/sources": () => [] });
    const registered = {
      name: "Units",
      version: "2",
      created: true,
      checks: [
        {
          code: "hub.source.no_total_population",
          severity: "warning",
          message:
            "the spatial units have no column total_population: data packages will not give the number of all residents, which the accessibility model needs",
          params: {},
        },
      ],
    };
    // The stub reads a request's body as text, which jsdom does not give for an uploaded file.
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST"
        ? Promise.resolve(jsonResponse(registered, 201))
        : fetchMock(input, init),
    );
    renderWithSession(<HubSourcesPage />, {
      session: { user: ADMIN },
    });
    const user = userEvent.setup();
    const form = await screen.findByRole("form", { name: "Register a source" });
    await user.upload(within(form).getByLabelText(/^File/), new File(["x"], "units.gpkg"));
    fireEvent.submit(form);
    expect(await screen.findByText("Source Units 2 registered.")).toBeInTheDocument();
    expect(screen.getByTestId("source-checks")).toHaveTextContent(
      "The spatial units have no column total_population",
    );
  });

  it("offers the origins of the spatial units as a layer type (#194)", async () => {
    stubApi({ "GET /hub/sources": () => [] });
    renderWithSession(<HubSourcesPage />, { session: { user: ADMIN } });
    const form = await screen.findByRole("form", { name: "Register a source" });
    const type = within(form).getByLabelText(/^Layer type/);
    await userEvent.setup().selectOptions(type, "origins (where residents live)");
    expect(type).toHaveValue("origins");
  });
});
