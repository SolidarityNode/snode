import L from "leaflet";

import { BETTER_ARM, COLOURS, MIDDLE, NEUTRAL_RAMP, NOT_REPORTED, WORSE_ARM } from "./styles";

/**
 * Coverage categories of the accessibility maps (#85; OQ-46 decision 6, colours by ADR 0026):
 * 90 % and above is better (blue), below 70 % is worse (orange), 70–90 % is the neutral middle.
 * The category comes from the backend (the most likely one over the draws); the page only draws it.
 */
export const CATEGORIES = ["at_least_90", "70_to_90", "below_70"] as const;
export type Category = (typeof CATEGORIES)[number];

/** A light tint for the spatial units, so the value written on them stays readable. */
export const UNIT_FILL: Record<Category, string> = {
  at_least_90: BETTER_ARM[0],
  "70_to_90": MIDDLE,
  below_70: WORSE_ARM[0],
};

/** The ring of a facility: the strong end of each arm, and a grey that shows on white. */
export const FACILITY_RING: Record<Category, string> = {
  at_least_90: BETTER_ARM[2],
  "70_to_90": NEUTRAL_RAMP[1],
  below_70: WORSE_ARM[2],
};

/** The symbol of a facility, so the category is never shown by colour alone. */
export const SYMBOL: Record<Category, string> = {
  at_least_90: "✓",
  "70_to_90": "!",
  below_70: "✕",
};

export function isCategory(value: unknown): value is Category {
  return typeof value === "string" && (CATEGORIES as readonly string[]).includes(value);
}

/** Style of a spatial unit: the tint of its category, grey when not reported. */
export function coverageUnitStyle(category: Category | null, warned: boolean): L.PathOptions {
  return {
    color: warned ? COLOURS.purple : COLOURS.dark,
    weight: warned ? 4 : 1,
    fillColor: category ? UNIT_FILL[category] : NOT_REPORTED,
    fillOpacity: 0.85,
    dashArray: category ? "" : "6 4",
  };
}

/** HTML of a facility mark (also used in the legend). */
export function facilityMarkHtml(category: Category | null): string {
  const ring = category ? FACILITY_RING[category] : COLOURS.grey;
  const symbol = category ? SYMBOL[category] : "–";
  const dashed = category ? "solid" : "dashed";
  return `<span class="facility-mark" style="border-color:${ring};border-style:${dashed}">${symbol}</span>`;
}

/** A facility on the map: a white circle, a thick ring in its category and a symbol. */
export function facilityMark(category: Category | null): L.DivIcon {
  return L.divIcon({
    className: "facility-mark-icon",
    html: facilityMarkHtml(category),
    iconSize: [26, 26],
    iconAnchor: [13, 13],
  });
}

/** A coverage as a percentage, rounded to a whole number ("86 %"). */
export function percent(value: number | null | undefined, lang: string): string {
  if (value === null || value === undefined) return "—";
  const p = Math.round(value * 100);
  return `${p.toLocaleString(lang === "el" ? "el-GR" : "en-GB")} %`;
}

/** A share of the draws, or a probability: one that is not 0 or 1 never reads as "0 %" or "100 %". */
export function drawShare(value: number | null | undefined, lang: string): string {
  if (value === null || value === undefined) return percent(value, lang);
  if (value > 0 && value < 0.005) return "<1 %";
  if (value < 1 && value >= 0.995) return ">99 %";
  return percent(value, lang);
}
