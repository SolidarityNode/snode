import type { Feature, FeatureCollection } from "geojson";

import type { MapLayer } from "./MapView";
import { COLOURS, facilityPoint } from "./styles";

/** Thin line of the road network, drawn over the coloured units (#252). */
export const NETWORK_COLOUR = "#4a5568";

/**
 * The road network and the facilities that offer a service, drawn over a results map so that a
 * colour can be read against the places and roads behind it. They are context only: not
 * clickable, never coloured by the better-to-worse scale.
 */
export function contextLayers(
  edges: FeatureCollection | null,
  facilities: FeatureCollection | null,
  serviceId: string,
  on: boolean,
): MapLayer[] {
  if (!on) return [];
  const out: MapLayer[] = [];
  if (edges) {
    out.push({
      id: "network",
      data: edges,
      style: () => ({ color: NETWORK_COLOUR, weight: 1.5, opacity: 0.75, dashArray: "" }),
      interactive: false,
    });
  }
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
