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
      // Blue filled, as an open facility on every map; white is kept for a closed one.
      point: (f) => ({
        ...facilityPoint(f),
        color: "#ffffff",
        weight: 1.5,
        fillColor: COLOURS.blue,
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

/** The nearest facility and the quickest route of one unit (#254), as the map draws them. */
export interface UnitRouteShape {
  facility_id: string;
  edge_ids: string[];
}

/**
 * The selected unit outlined, its quickest route in yellow over a dark casing and its nearest
 * facility in yellow, as in Find a service (#254). Drawn last, over the context layers; never a
 * colour of the better-to-worse scale (ADR 0026). `route` null: only the outline.
 */
export function routeLayers(
  units: FeatureCollection | null,
  edges: FeatureCollection | null,
  facilities: FeatureCollection | null,
  unitId: string,
  route: UnitRouteShape | null,
): MapLayer[] {
  if (!unitId) return [];
  const out: MapLayer[] = [];
  if (units) {
    out.push({
      id: "route-unit",
      data: {
        type: "FeatureCollection",
        features: units.features.filter((f) => String(f.id ?? "") === unitId),
      },
      style: () => ({ color: COLOURS.dark, weight: 4, fill: false, dashArray: "" }),
      interactive: false,
    });
  }
  if (!route) return out;
  if (edges && route.edge_ids.length > 0) {
    const onRoute: FeatureCollection = {
      type: "FeatureCollection",
      features: edges.features.filter((f) => route.edge_ids.includes(String(f.id ?? ""))),
    };
    out.push(
      { id: "route-casing", data: onRoute, style: () => ROUTE_CASING, interactive: false },
      { id: "route", data: onRoute, style: () => ROUTE_STYLE, interactive: false },
    );
  }
  if (facilities) {
    out.push({
      id: "route-facility",
      data: {
        type: "FeatureCollection",
        features: facilities.features.filter((f) => String(f.id ?? "") === route.facility_id),
      },
      point: (f) => ({
        ...facilityPoint(f, true),
        color: COLOURS.dark,
        fillColor: SUGGESTED_COLOUR,
        fillOpacity: 1,
      }),
      tooltip: (f) => String((f.properties as { name?: string } | null)?.name ?? f.id ?? ""),
    });
  }
  return out;
}
