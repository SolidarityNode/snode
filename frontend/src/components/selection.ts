import type { Schemas } from "../api/client";

export interface Selection {
  group: string;
  service: string;
  indicator: string;
}

/** Group id of the all-residents lens (Spec 01 R8; ADR 0021). */
export const ALL_RESIDENTS = "ALL";

/** First view of a run: all residents first when the run reports them (Spec 01 §8.4). */
export function defaultSelection(
  catalog: Schemas["CatalogOut"],
  indicators: Schemas["IndicatorOut"][],
  allResidents = false,
): Selection {
  const first = ["service_gap", "travel_time_walk_min"];
  return {
    group: allResidents ? ALL_RESIDENTS : (catalog.groups[0]?.group_id ?? ""),
    service: catalog.services[0]?.service_id ?? "",
    indicator:
      first.map((id) => indicators.find((i) => i.id === id)?.id).find(Boolean) ??
      indicators[0]?.id ??
      "",
  };
}
