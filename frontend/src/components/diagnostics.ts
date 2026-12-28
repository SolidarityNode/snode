import type { FeatureCollection } from "geojson";

import type { Schemas } from "../api/client";
import type { Translate } from "../i18n/context";
import { label } from "./labels";

/** What a run, or a preview, says about its own calculation. */
export type Diagnostics = Record<string, unknown> | null | undefined;

/**
 * Groups with no result for a service in any spatial unit of the municipality, because a value
 * they need is missing (ADR 0021; #73), with the reason in words.
 */
export function notComputedGroups(
  t: Translate,
  diagnostics: Diagnostics,
  catalog: Schemas["CatalogOut"] | null,
  units: FeatureCollection | null,
  service: string | undefined,
): Map<string, string> {
  const notComputed =
    (diagnostics?.not_computed as
      { unit_id: string; group_id: string; service_id: string; parameter: string }[] | undefined) ??
    [];
  const out = new Map<string, string>();
  const core = (units?.features ?? []).filter(
    (f) => (f.properties as { role?: string } | null)?.role !== "buffer",
  );
  const municipality = new Map(
    core.map((f) => [
      String(f.id),
      (f.properties as { municipality_id?: string } | null)?.municipality_id ?? "",
    ]),
  );
  for (const g of catalog?.groups ?? []) {
    const cells = notComputed.filter((c) => c.group_id === g.group_id && c.service_id === service);
    if (core.length === 0 || new Set(cells.map((c) => c.unit_id)).size < core.length) continue;
    out.set(
      g.group_id,
      t("results.not_computed_reason", {
        parameters: [...new Set(cells.map((c) => label(t, "parameter", c.parameter)))].join(", "),
        places: [...new Set(cells.map((c) => municipality.get(c.unit_id) ?? c.unit_id))]
          .sort()
          .join(", "),
      }),
    );
  }
  return out;
}

/**
 * Traffic and parking without a value, in words, or "" when none is missing: factor 1 and 0
 * minutes were used (OQ-53).
 */
export function carTimeDefaults(t: Translate, diagnostics: Diagnostics): string {
  const rows =
    (diagnostics?.car_time_defaults as
      { parameter: string; zone_type: string | null }[] | undefined) ?? [];
  const byParameter = new Map<string, string[]>();
  for (const r of rows) {
    const zone = r.zone_type ? label(t, "zone_type", r.zone_type) : t("results.whole_area");
    byParameter.set(r.parameter, [...(byParameter.get(r.parameter) ?? []), zone]);
  }
  return [...byParameter]
    .map(([p, zones]) => `${label(t, "parameter", p)} (${zones.join(", ")})`)
    .join("; ");
}
