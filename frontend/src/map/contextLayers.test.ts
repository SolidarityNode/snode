import type { Feature, FeatureCollection } from "geojson";
import { describe, expect, it } from "vitest";

import { CLOSED_STYLE, contextLayers, originLayer } from "./contextLayers";

const collection = (features: Feature[]): FeatureCollection => ({
  type: "FeatureCollection",
  features,
});
const point = (id: string, services: Record<string, unknown>): Feature => ({
  type: "Feature",
  id,
  properties: { name: `Facility ${id}`, services },
  geometry: { type: "Point", coordinates: [0, 0] },
});

describe("network and facilities over a results map", () => {
  const edges = collection([]);
  const facilities = collection([point("F1", { "S-HC": {} }), point("F2", { "S-SD": {} })]);

  it("draws the network and only the facilities that offer the chosen service", () => {
    const layers = contextLayers(edges, facilities, "S-HC", true);
    expect(layers.map((l) => l.id)).toEqual(["network", "context-facilities"]);
    expect(layers[1]?.data.features.map((f) => f.id)).toEqual(["F1"]);
    // Context only: never clickable.
    expect(layers[0]?.interactive).toBe(false);
  });

  it("draws the roads the scenario closes thick and dashed", () => {
    const line = (id: string): Feature => ({
      type: "Feature",
      id,
      properties: {},
      geometry: { type: "LineString", coordinates: [] },
    });
    const network = contextLayers(
      collection([line("E01"), line("E02")]),
      null,
      "S-HC",
      true,
      new Set(["E02"]),
    )[0];
    expect(network?.style?.(line("E02"))).toEqual(CLOSED_STYLE);
    expect(network?.style?.(line("E01"))).not.toEqual(CLOSED_STYLE);
  });

  it("draws the starting point of every unit, larger for the chosen one", () => {
    const node = (id: string, kind: string, unit: string): Feature => ({
      type: "Feature",
      id,
      properties: { kind, unit_id: unit },
      geometry: { type: "Point", coordinates: [0, 0] },
    });
    const nodes = collection([
      node("N-A1", "unit_centroid", "A1"),
      node("N-F1", "facility_access", "A2"),
      node("N-A3", "unit_centroid", "A3"),
    ]);
    const layer = originLayer(nodes, "A3");
    expect(layer?.data.features.map((f) => f.id)).toEqual(["N-A1", "N-A3"]);
    const radius = (id: string) =>
      layer?.point?.(layer.data.features.find((f) => f.id === id) as Feature).radius;
    expect(radius("N-A3")).toBeGreaterThan(radius("N-A1") ?? 0);
    expect(contextLayers(null, null, "S", true, new Set(), nodes).map((l) => l.id)).toEqual([
      "origins",
    ]);
  });

  it("draws nothing when it is switched off, and skips what is missing", () => {
    expect(contextLayers(edges, facilities, "S-HC", false)).toEqual([]);
    expect(contextLayers(null, null, "S-HC", true)).toEqual([]);
    expect(contextLayers(null, facilities, "S-HC", true).map((l) => l.id)).toEqual([
      "context-facilities",
    ]);
  });
});
