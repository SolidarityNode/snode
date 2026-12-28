import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { I18nProvider } from "../i18n/I18nProvider";
import { WalkingSlopeNote } from "./WalkingSlopeNote";

function show(record?: { walking_edges: number; without_slope: number }) {
  const diagnostics = record && { walking_slope: { function: "tobler1993", ...record } };
  render(
    <I18nProvider>
      <WalkingSlopeNote diagnostics={diagnostics} />
    </I18nProvider>,
  );
  return screen.queryByTestId("walking-slope")?.textContent ?? null;
}

describe("WalkingSlopeNote", () => {
  it("names the slope function when every walking road has a slope", () => {
    const text = show({ walking_edges: 19, without_slope: 0 });
    expect(text).toContain("Tobler");
    expect(text).not.toContain("flat");
  });

  it("counts the roads that have no slope", () => {
    const text = show({ walking_edges: 19, without_slope: 4 });
    expect(text).toContain("Tobler");
    expect(text).toContain("4 of the 19");
  });

  it("says that roads count as flat when the data have no slope", () => {
    const text = show({ walking_edges: 19, without_slope: 19 });
    expect(text).toContain("all roads count as flat");
    expect(text).not.toContain("Tobler");
  });

  it("says nothing for a run that did not record it", () => {
    expect(show()).toBeNull();
  });
});
