import { act, render, screen } from "@testing-library/react";
import type { FeatureCollection } from "geojson";
import { describe, expect, it } from "vitest";

import { useT } from "../i18n/context";
import { I18nProvider } from "../i18n/I18nProvider";
import { MapView, type MapLayer } from "./MapView";

const LAYERS: MapLayer[] = [
  {
    id: "facilities",
    data: {
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          properties: { feature_id: "F1" },
          geometry: { type: "Point", coordinates: [20, 35] },
        },
      ],
    } satisfies FeatureCollection,
  },
];

function Harness() {
  const { setLang } = useT();
  return (
    <>
      <button
        type="button"
        onClick={() => {
          setLang("el");
        }}
      >
        el
      </button>
      <MapView label="map" layers={LAYERS} basemap="blank" />
    </>
  );
}

describe("MapView", () => {
  it("draws its layers again after a language switch", () => {
    const { container } = render(
      <I18nProvider>
        <Harness />
      </I18nProvider>,
    );
    const markers = () => container.querySelectorAll(".leaflet-overlay-pane path").length;
    expect(markers()).toBe(1);
    act(() => {
      screen.getByRole("button", { name: "el" }).click();
    });
    expect(markers()).toBe(1);
  });
});
