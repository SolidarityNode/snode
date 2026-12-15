import type { Feature } from "geojson";
import type L from "leaflet";

/** Okabe–Ito colours (readable with the common forms of colour blindness). */
export const COLOURS = {
  orange: "#E69F00",
  /** Outline of units at the edge of the municipality: not a colour of the better/worse scale. */
  purple: "#CC79A7",
  vermillion: "#D55E00",
  blue: "#0072B2",
  sky: "#56B4E9",
  green: "#009E73",
  grey: "#7a7a7a",
  dark: "#1d2433",
};

/**
 * One scale for every map (#252): the colour says better or worse, never only the value. Blue is
 * better, orange worse, a light neutral is the middle. Indicators without a direction (counts,
 * noise) use a neutral grey ramp so they never look good or bad. Checked with the `dataviz`
 * validator (monotone lightness, step size and light-end contrast of each arm, Okabe–Ito hues
 * that stay apart under protanopia and deuteranopia).
 */
export const BETTER_ARM = ["#7DB0D8", "#3D8CC4", "#0072B2"] as const; // light → dark, mild → best
export const WORSE_ARM = ["#E5A53A", "#D46B00", "#B03F00"] as const; // light → dark, mild → worst
export const MIDDLE = "#F0F0F0";
/** Grey ramp, light to dark: indicators without a direction and the uncertainty map. */
export const NEUTRAL_RAMP = ["#ABABAB", "#898989", "#676767", "#464646", "#262626"] as const;

/** Which way an indicator is better: lower, higher, or neither. */
export type Better = "lower" | "higher" | null | undefined;

/** Class colours of a value scale, in order of increasing value (5 classes). */
export function valueColours(better: Better): string[] {
  const best: string[] = [BETTER_ARM[2], BETTER_ARM[0], MIDDLE, WORSE_ARM[0], WORSE_ARM[2]];
  if (better === "lower") return best;
  if (better === "higher") return [...best].reverse();
  return [...NEUTRAL_RAMP];
}

/**
 * The 7 colours of a difference map (A − B), from the most negative to the most positive. When
 * lower is better a negative difference is better, and the other way round. Without a direction
 * the colours follow the size of the difference only (see {@link differenceColour}).
 */
export function differenceColours(better: Better): string[] {
  const best: string[] = [BETTER_ARM[2], BETTER_ARM[1], BETTER_ARM[0]];
  const worst: string[] = [WORSE_ARM[0], WORSE_ARM[1], WORSE_ARM[2]];
  if (better === "lower") return [...best, MIDDLE, ...worst];
  if (better === "higher") return [...[...worst].reverse(), MIDDLE, ...[...best].reverse()];
  const [a, b, c] = NEUTRAL_RAMP;
  return [c, b, a, MIDDLE, a, b, c];
}

type Props = Record<string, unknown>;

function props(f: Feature): Props {
  return f.properties ?? {};
}

export function unitStyle(f: Feature): L.PathOptions {
  const p = props(f);
  const buffer = p.role === "buffer";
  const warned = p.edge_effect_warning === true;
  return {
    color: warned ? COLOURS.purple : buffer ? COLOURS.grey : COLOURS.dark,
    weight: warned ? 4 : buffer ? 1.5 : 2,
    dashArray: buffer ? "6 4" : "",
    fillColor: buffer ? "#d9d9d9" : "#cfe3f1",
    fillOpacity: 0.5,
  };
}

/** Overlay marking quality: hatching for estimated, dots for open data, none for verified. */
export function qualityOverlay(f: Feature): L.PathOptions {
  const q = props(f).quality;
  const pattern = q === "estimated" ? "url(#sn-hatch)" : q === "open_data" ? "url(#sn-dots)" : "";
  return { stroke: false, fillColor: pattern, fillOpacity: pattern ? 0.35 : 0 };
}

export function facilityPoint(f: Feature, highlighted = false): L.CircleMarkerOptions {
  const p = props(f);
  const closed = p.closed === true;
  const verified = p.quality === "verified_by_municipality";
  return {
    radius: highlighted ? 10 : 8,
    color: closed ? COLOURS.grey : highlighted ? COLOURS.vermillion : COLOURS.blue,
    weight: highlighted ? 4 : 2,
    dashArray: closed ? "2 3" : "",
    fillColor: closed ? "#ffffff" : highlighted ? COLOURS.vermillion : COLOURS.blue,
    fillOpacity: verified && !closed ? 0.9 : 0.2,
  };
}

export function edgeStyle(f: Feature, closed = false): L.PathOptions {
  const p = props(f);
  if (!closed && p.steps === true) {
    // A flight of steps on foot (#63; OQ-36): short thick rungs, like the steps of a stair.
    return { color: COLOURS.dark, weight: 7, dashArray: "2 4", lineCap: "butt", opacity: 0.85 };
  }
  return {
    color: closed ? COLOURS.vermillion : COLOURS.dark,
    weight: closed ? 6 : p.closable === true ? 4 : 2.5,
    dashArray: closed ? "6 6" : "",
    opacity: 0.85,
  };
}

/** A network node on the study area map: a small dot (its details give the elevation, #63). */
export function nodePoint(): L.CircleMarkerOptions {
  return { radius: 3, color: COLOURS.dark, weight: 1, fillColor: COLOURS.dark, fillOpacity: 1 };
}

/** A public transport stop: a white dot ringed in green (#64). */
export function stopPoint(): L.CircleMarkerOptions {
  return { radius: 5, color: COLOURS.green, weight: 3, fillColor: "#ffffff", fillOpacity: 1 };
}

/**
 * Zone type for traffic and parking (#208; OQ-53, OQ-54): an outline only, so the units stay
 * readable beneath it. Each type has its own colour and line pattern, so it reads without colour.
 */
export const ZONE_LINES: Record<string, { color: string; dashArray: string; legend: string }> = {
  urban: { color: COLOURS.vermillion, dashArray: "", legend: "" },
  peri_urban: { color: COLOURS.orange, dashArray: "10 5", legend: "5 2" },
  rural: { color: COLOURS.green, dashArray: "2 6", legend: "1 3" },
};

export function zoneStyle(f: Feature): L.PathOptions {
  const line = ZONE_LINES[String(props(f).zone_type)];
  return {
    color: line?.color ?? COLOURS.grey,
    dashArray: line?.dashArray ?? "",
    weight: 4,
    opacity: 0.9,
    fill: false,
    lineCap: "butt",
  };
}

/** A public transport line, drawn stop to stop (#64). */
export function transitLineStyle(): L.PathOptions {
  return { color: COLOURS.green, weight: 3, opacity: 0.8, dashArray: "8 6" };
}

/** Uncertainty map: the neutral grey ramp, narrow to wide interval (never the blue of "better"). */
export const UNCERTAINTY: readonly string[] = NEUTRAL_RAMP;
/** Fixed class breaks of probability outputs (0–1, five classes of 0.2). */
export const PROBABILITY_BREAKS = [0.2, 0.4, 0.6, 0.8];
/** Fill of units without a reported value. */
export const NOT_REPORTED = "#d9d9d9";

/** A classed colour scale: `breaks.length + 1` classes, coloured from `colours`. */
export interface ColourScale {
  colours: string[];
  breaks: number[];
  /** Fixed 0–1 scale of a probability output (labelled as a probability). */
  probability: boolean;
}

/** Equal-interval class breaks between min and max (display only). */
export function classBreaks(values: number[], classes: number): number[] {
  if (values.length === 0) return [];
  const min = Math.min(...values);
  const max = Math.max(...values);
  if (min === max) return [min];
  return Array.from({ length: classes - 1 }, (_, i) => min + ((i + 1) * (max - min)) / classes);
}

/**
 * Scale of central values, coloured by the indicator's direction (`better`). Probability outputs always use the fixed 0–1 scale; other outputs use
 * equal intervals over `values`. Comparison screens pass the values of **both** runs, so both
 * maps share one scale and one legend.
 */
export function valueScale(
  values: number[],
  probability: boolean,
  better: Better = null,
): ColourScale {
  const colours = valueColours(better);
  return probability
    ? { colours, breaks: PROBABILITY_BREAKS, probability: true }
    : { colours, breaks: classBreaks(values, colours.length), probability: false };
}

/** Scale of interval widths (`high − low`) for the uncertainty map. */
export function widthScale(widths: number[]): ColourScale {
  return {
    colours: [...UNCERTAINTY],
    breaks: classBreaks(widths, UNCERTAINTY.length),
    probability: false,
  };
}

/** Width of an interval, or `null` when either end is missing. */
export function intervalWidth(low: number | null, high: number | null): number | null {
  return low === null || high === null ? null : Math.max(0, high - low);
}

export function scaleColour(scale: ColourScale, value: number | null): string {
  if (value === null) return NOT_REPORTED;
  const index = scale.breaks.filter((b) => value > b).length;
  return scale.colours[Math.min(index, scale.colours.length - 1)] ?? COLOURS.grey;
}

/** Number of classes a scale actually uses (one when every value is the same). */
export function scaleClasses(scale: ColourScale): number {
  return Math.min(scale.colours.length, scale.breaks.length + 1);
}

/** Colour of a difference A − B on the difference map, in steps of a third of the largest one. */
export function differenceColour(value: number, maxAbs: number, better: Better = null): string {
  const colours = differenceColours(better);
  const middle = colours[3] ?? MIDDLE;
  if (maxAbs === 0 || value === 0) return middle;
  const step = Math.min(3, Math.ceil((Math.abs(value) / maxAbs) * 3));
  // Without a direction only the size counts: both signs use the same grey of that size.
  if (better !== "lower" && better !== "higher") return NEUTRAL_RAMP[step - 1] ?? middle;
  return colours[value < 0 ? 3 - step : 3 + step] ?? middle;
}

/** Style of a unit on a results map: fill from a scale, orange outline for edge effect. */
export function resultStyle(reported: boolean, warned: boolean, fill: string): L.PathOptions {
  return {
    color: warned ? COLOURS.purple : COLOURS.dark,
    weight: warned ? 4 : 1,
    fillColor: reported ? fill : NOT_REPORTED,
    fillOpacity: 0.8,
    dashArray: reported ? "" : "6 4",
  };
}
