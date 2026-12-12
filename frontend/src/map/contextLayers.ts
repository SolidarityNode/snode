import type { Feature, FeatureCollection } from "geojson";

import type { MapLayer } from "./MapView";
import { COLOURS, facilityPoint } from "./styles";

/** Thin line of the road network, drawn over the coloured units (#252). */
export const NETWORK_COLOUR = "#4a5568";
/** A road the scenario closes: thick, dark and dashed, so it is never read as a value colour. */
/** The starting point of a unit: the network node its travel times are measured from. */
export const ORIGIN_COLOUR = "#1d2433";
/** The suggested facility (Find a service): Okabe–Ito yellow with a dark edge, readable on light maps. */
export const SUGGESTED_COLOUR = "#F0E442";
/** The quickest route to the suggested facility: yellow over a dark casing, as that facility. */
export const ROUTE_STYLE = { color: SUGGESTED_COLOUR, weight: 5, opacity: 1, dashArray: "" };
export const ROUTE_CASING = { color: COLOURS.dark, weight: 9, opacity: 0.9, dashArray: "" };
export const CLOSED_STYLE = { color: "#1d2433", weight: 5, opacity: 0.95, dashArray: "6 5" };

/**
 * The road network and the facilities that offer a service, drawn over a results map so that a
 * colour can be read against the places and roads behind it. They are context only: not
 * clickable, never coloured by the better-to-worse scale. Roads the scenario closes (`closed`,
 * edge ids) are drawn thick and dashed, and each unit's starting point (`nodes`) as a small dot.
 */
export function contextLayers(
  edges: FeatureCollection | null,
  facilities: FeatureCollection | null,
  serviceId: string,
  on: boolean,
  closed: ReadonlySet<string> = new Set(),
  nodes: FeatureCollection | null = null,
): MapLayer[] {
  if (!on) return [];
  const out: MapLayer[] = [];
  if (edges) {
    out.push({
      id: "network",
      data: edges,
      style: (f) =>
        closed.has(String(f.id ?? ""))
          ? CLOSED_STYLE
          : { color: NETWORK_COLOUR, weight: 1.5, opacity: 0.75, dashArray: "" },
      interactive: false,
    });
  }
  const origins = originLayer(nodes);
  if (origins) out.push(origins);
  if (facilities) {
    const offered: FeatureCollection = {
      type: "FeatureCollection",
      features: facilities.features.filter((f: Feature) => {
        const services = (f.properties as { services?: Record<string, unknown> } | null)?.services;
        return services !== undefined && serviceId in services;
      }),
    };
    out.push({
      id: "context-facilities",
      data: offered,
      point: (f) => ({
        ...facilityPoint(f),
        color: COLOURS.dark,
        weight: 2,
        fillColor: "#ffffff",
        fillOpacity: 1,
      }),
      tooltip: (f) => String((f.properties as { name?: string } | null)?.name ?? f.id ?? ""),
    });
  }
  return out;
}

/**
 * The starting point of every unit: its node on the network (`kind` unit_centroid), from which
 * travel times are measured. `start` is drawn larger (Find a service).
 */
export function originLayer(nodes: FeatureCollection | null, start = ""): MapLayer | null {
  if (!nodes) return null;
  const data: FeatureCollection = {
    type: "FeatureCollection",
    features: nodes.features.filter(
      (f) => (f.properties as { kind?: string } | null)?.kind === "unit_centroid",
    ),
  };
  const unitOf = (f: Feature) => (f.properties as { unit_id?: string } | null)?.unit_id ?? "";
  return {
    id: "origins",
    data,
    point: (f) => ({
      radius: unitOf(f) === start ? 7 : 4,
      color: "#ffffff",
      weight: 1.5,
      fillColor: ORIGIN_COLOUR,
      fillOpacity: 1,
    }),
    interactive: false,
  };
}
