import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Schemas } from "../api/client";
import { indicator, run } from "../test/results";
import { renderWithSession, stubApi } from "../test/utils";
import { SamplesPanel } from "./SamplesPanel";

type Run = Schemas["RunOut"];

function base(extra: Partial<Run>): Run {
  return run("r1", [indicator("risk", "probability")], {
    samples_retention_days: 30,
    samples_keep: false,
    ...extra,
  }) as unknown as Run;
}

function Harness({ initial }: { initial: Run }) {
  const [current, setCurrent] = useState(initial);
  return <SamplesPanel run={current} onChange={setCurrent} />;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("SamplesPanel", () => {
  it("offers the download and says until when the samples are kept", async () => {
    stubApi({});
    renderWithSession(
      <Harness
        initial={base({ samples_state: "available", samples_expires_at: "2027-01-02T10:00:00Z" })}
      />,
    );
    const link = await screen.findByRole("link", { name: "Download samples (Parquet)" });
    expect(link).toHaveAttribute("href", expect.stringContaining("samples=true"));
    const expiry = screen.getByTestId("samples-expiry");
    expect(expiry).toHaveTextContent("Samples kept until 02/01/2027");
    expect(expiry).toHaveAttribute(
      "title",
      expect.stringContaining("Results, maps and summaries stay"),
    );
  });

  it("locks the download once deleted and lets a viewer recompute from the notice", async () => {
    const deleted = base({ samples_state: "deleted", samples_deleted_at: "2027-01-02T10:00:00Z" });
    const { calls } = stubApi({
      "POST /runs/r1/samples/recompute": () => ({ ...deleted, samples_state: "recomputing" }),
      "GET /runs/r1": () => ({
        ...deleted,
        samples_state: "available",
        samples_deleted_at: null,
        samples_expires_at: "2027-02-05T10:00:00Z",
      }),
    });
    renderWithSession(<Harness initial={deleted} />, {
      session: {
        user: {
          id: 3,
          name: "viewer",
          email: "viewer@example.invalid",
          role: "viewer",
          active: true,
          language: null,
        },
      },
    });
    expect(screen.queryByRole("link", { name: "Download samples (Parquet)" })).toBeNull();
    expect(screen.getByTestId("samples-expiry")).toHaveTextContent("Samples deleted on 02/01/2027");
    await userEvent.click(screen.getByRole("button", { name: "Download samples (Parquet)" }));
    expect(screen.getByTestId("samples-notice")).toHaveTextContent(
      "deleted on 02/01/2027. After Recompute samples they are available for 30 days.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Recompute samples" }));
    expect(calls.some((c) => c.method === "POST" && c.path === "/runs/r1/samples/recompute")).toBe(
      true,
    );
    expect(await screen.findByText("Recomputing samples…", { exact: false })).toBeInTheDocument();
    expect(
      await screen.findByRole("link", { name: "Download samples (Parquet)" }, { timeout: 3000 }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("samples-expiry")).toHaveTextContent("Samples kept until 05/02/2027");
  });

  it("shows nothing for a run without samples", () => {
    stubApi({});
    renderWithSession(<Harness initial={base({ samples_state: "none" })} />);
    expect(screen.queryByTestId("samples")).toBeNull();
  });
});
