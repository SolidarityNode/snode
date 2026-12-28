import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { DiagnosticBanner } from "../components/DiagnosticBanner";
import { renderWithSession, SESSION } from "../test/utils";
import { MethodPage } from "./MethodPage";

afterEach(() => {
  localStorage.clear();
});

describe("MethodPage", () => {
  it("names the model of each kind of run; only the diagnostic one is flagged", () => {
    renderWithSession(<MethodPage />);
    expect(screen.getByRole("heading", { name: "The method" })).toBeVisible();
    const model = screen.getByTestId("method-model");
    expect(model).toHaveTextContent(
      "Runs of the current situation use the accessibility model (paper1-service-gap, version 0.1.0). " +
        "The accessibility model computes the demand, the supply and the service gap, and it is the " +
        "method of Paper 1.",
    );
    expect(model).not.toHaveTextContent("not research results");
    const scenarios = screen.getByTestId("method-scenario-model");
    expect(scenarios).toHaveTextContent(
      "Runs of scenarios that change something use the model diagnostic-v0, version 0.3.2.",
    );
    expect(scenarios).toHaveTextContent("its numbers are not research results");
  });

  it("lists what is computed and the next steps, each linking to the roadmap", () => {
    renderWithSession(<MethodPage />);
    expect(within(screen.getByTestId("method-computed")).getAllByRole("listitem")).toHaveLength(7);
    expect(screen.getByRole("heading", { name: "Next steps" })).toBeVisible();
    const next = within(screen.getByTestId("method-next"));
    expect(next.getAllByRole("listitem")).toHaveLength(4);
    for (const link of next.getAllByRole("link", { name: "roadmap" })) {
      expect(link).toHaveAttribute("href", "https://solidaritynode.github.io/snode/dev/roadmap/");
    }
    expect(
      screen.getByRole("link", { name: "Concepts: the method in plain words" }),
    ).toHaveAttribute(
      "href",
      "https://solidaritynode.github.io/snode/dev/concepts/#the-method-behind-the-results",
    );
  });

  it("is in Greek, with Greek user-guide links, when Greek is chosen", () => {
    localStorage.setItem("sn-lang", "el");
    renderWithSession(<MethodPage />);
    expect(screen.getByTestId("method-model")).toHaveTextContent(
      "χρησιμοποιούν το μοντέλο προσβασιμότητας (paper1-service-gap, έκδοση 0.1.0)",
    );
    expect(screen.getByRole("heading", { name: "Επόμενα βήματα" })).toBeVisible();
    expect(screen.getAllByRole("link", { name: "πορεία ανάπτυξης" })[0]).toHaveAttribute(
      "href",
      "https://solidaritynode.github.io/snode/dev/el/roadmap/",
    );
  });

  it("does not claim a model or offer links before the configuration is known", () => {
    renderWithSession(<MethodPage />, { session: { config: null } });
    expect(screen.queryByTestId("method-model")).not.toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});

describe("DiagnosticBanner", () => {
  it("links to the method page", () => {
    renderWithSession(<DiagnosticBanner />, { session: SESSION });
    expect(screen.getByRole("link", { name: "What the platform computes" })).toHaveAttribute(
      "href",
      "/method",
    );
  });
});
