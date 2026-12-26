import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { HubFacilityPage } from "../pages/hub/HubFacilityPage";
import { renderWithSession, stubApi } from "../test/utils";
import { serviceInputs } from "./serviceInputs";

describe("capacity inputs of a service (OQ-42, #76)", () => {
  it("sends the inputs with their source levels; empty fields are left out", async () => {
    const { calls } = stubApi({
      "GET /hub/facilities": () => [
        {
          facility_id: "HF-000002",
          municipality_id: "M-A",
          quality: "estimated",
          valid_from: "2026-12-01",
          valid_to: null,
          x: 0,
          y: 0,
          properties: { name: "Service desk 2" },
        },
      ],
      "GET /hub/facilities/HF-000002/history": () => [],
      "POST /hub/facilities/edits": () => new Response("{}", { status: 409 }),
    });
    renderWithSession(<HubFacilityPage />, {
      path: "/facilities/HF-000002",
      route: "/facilities/:facilityId",
      session: {
        user: {
          id: 1,
          name: "admin",
          email: "admin@example.invalid",
          role: "admin",
          active: true,
          language: null,
        },
      },
    });
    await userEvent.type(await screen.findByLabelText("Service"), "S-SD");
    await userEvent.type(screen.getByLabelText(/^Staff hours per week/), "52.5");
    await userEvent.selectOptions(
      screen.getByLabelText("Source level of the staff and their hours"),
      "regulatory data",
    );
    await userEvent.click(screen.getByRole("button", { name: "Create the changeset" }));
    await waitFor(() => {
      expect(calls.some((c) => c.method === "POST")).toBe(true);
    });
    const body = calls.find((c) => c.method === "POST")?.body as { services: unknown[] };
    expect(body.services).toEqual([
      serviceInputs({ service_id: "S-SD", staff_hours_week: "52.5", staff_source: "regulatory" }),
    ]);
    expect(body.services[0]).toMatchObject({
      staff_hours_week: 52.5,
      staff_source: "regulatory",
      declared_max_week: null,
      opening_hours: null,
    });
  });
});
