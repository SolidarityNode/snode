import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Schemas } from "../api/client";
import { I18nProvider } from "../i18n/I18nProvider";
import { ResultSelectors } from "./ResultSelectors";
import { ALL_RESIDENTS, defaultSelection } from "./selection";

const CATALOG: Schemas["CatalogOut"] = {
  groups: [{ group_id: "G-OLD", name: "Older people", definition_rule: "age >= 65" }],
  services: [{ service_id: "S-HC", name: "Home care", service_unit: "hour" }],
};
const INDICATORS: Schemas["IndicatorOut"][] = [
  {
    id: "estimated_demand",
    label: "Estimated demand",
    unit: "service units per week",
    deterministic: false,
    group_dependent: true,
    additive: false,
  },
  {
    id: "service_gap",
    label: "Service gap",
    unit: "service units per week",
    deterministic: false,
    group_dependent: true,
    additive: false,
    better: "lower",
  },
];

function groups(allResidents: boolean): string[] {
  render(
    <I18nProvider>
      <ResultSelectors
        catalog={CATALOG}
        indicators={INDICATORS}
        value={defaultSelection(CATALOG, INDICATORS, allResidents)}
        onChange={vi.fn()}
        allResidents={allResidents}
      />
    </I18nProvider>,
  );
  const select = screen.getByRole("combobox", { name: "Group" });
  return within(select)
    .getAllByRole("option")
    .map((o) => o.textContent);
}

describe("ResultSelectors", () => {
  it("lists all residents first when the run reports them (Spec 01 §8.4)", () => {
    expect(groups(true)).toEqual(["All residents", "Older people"]);
    expect(screen.getByRole("combobox", { name: "Group" })).toHaveValue(ALL_RESIDENTS);
    expect(screen.getByRole("combobox", { name: "Indicator" })).toHaveValue("service_gap");
  });

  it("lists only the package groups for a run without the lens", () => {
    expect(groups(false)).toEqual(["Older people"]);
  });
});
