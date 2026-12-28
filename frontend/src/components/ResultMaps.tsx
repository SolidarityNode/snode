import type { Feature, FeatureCollection } from "geojson";
import { useMemo, useState } from "react";

import type { Schemas } from "../api/client";
import { useSession } from "../app/session";
import { useT } from "../i18n/context";
import { contextLayers, routeLayers, type UnitRouteShape } from "../map/contextLayers";
import { MapView, type MapLayer } from "../map/MapView";
import {
  intervalWidth,
  qualityOverlay,
  resultStyle,
  scaleColour,
  widthScale,
  type ColourScale,
} from "../map/styles";
import {
  displayUnit,
  intervalText,
  isProbability,
  label,
  legendUnit,
  num,
  readText,
  scaleEnds,
} from "./labels";
import type { MapOptionsValue } from "./MapOptions";
import { ScaleLegend } from "./ScaleLegend";
import type { Selection } from "./selection";
import { UncertaintyWords } from "./UncertaintyWords";

type Row = Schemas["ResultRow"];

/** The layers of the data version behind a result, `null` while missing. */
export interface ResultPlaces {
  units: FeatureCollection | null;
  facilities: FeatureCollection | null;
  edges: FeatureCollection | null;
  nodes: FeatureCollection | null;
}

/** The indicator whose range the uncertainty map shows, in a run that has it (Spec 01 R31). */
const GAP_RATIO = "service_gap_ratio";

/**
 * The map of the values per spatial unit with its legend and, when asked for, the map of how wide
 * the range is next to it: that of the gap ratio where the run has one (Spec 01 R31, #83), so
 * large and small spatial units compare, or that of the chosen indicator. Shared by the page of a run and the preview in the scenario editor
 * (#157). Display only.
 */
export function ResultMaps({
  mapLabel,
  rows,
  allRows,
  indicators,
  selection,
  serviceName,
  indicator,
  unitOfMeasure,
  interval,
  scale,
  places,
  closed,
  options,
  selectedUnit,
  onSelect,
  route,
}: {
  mapLabel: string;
  /** The rows of the chosen group, service and indicator. */
  rows: Row[];
  /** The rows of every group, service and indicator, where the gap ratio is found. */
  allRows: Row[];
  indicators: Schemas["IndicatorOut"][];
  selection: Selection;
  serviceName: string;
  indicator: Schemas["IndicatorOut"] | undefined;
  unitOfMeasure: string;
  interval: string;
  scale: ColourScale;
  places: ResultPlaces;
  /** Roads the scenario closes. */
  closed: ReadonlySet<string>;
  options: MapOptionsValue;
  selectedUnit: string;
  /** A click on a spatial unit that has a value. */
  onSelect: (unit: string) => void;
  /** The selected unit's route (#254): `null` while unknown, `undefined` when there are none. */
  route?: UnitRouteShape | null | undefined;
}) {
  const { t, lang } = useT();
  const { config } = useSession();
  const { units, facilities, edges, nodes } = places;
  const { quality, context } = options;
  const [ownRange, setOwnRange] = useState(false);
  const gapRatio = indicators.find((i) => i.id === GAP_RATIO);
  const canChoose = gapRatio !== undefined && selection.indicator !== GAP_RATIO;
  const showGapRatio = canChoose && !ownRange;
  // The rows, indicator and unit of the uncertainty map.
  const rangeRows = useMemo(
    () =>
      showGapRatio
        ? allRows.filter(
            (r) =>
              r.group_id === selection.group &&
              r.service_id === selection.service &&
              r.indicator === GAP_RATIO,
          )
        : rows,
    [showGapRatio, allRows, rows, selection.group, selection.service],
  );
  const rangeIndicator = showGapRatio ? GAP_RATIO : selection.indicator;
  const rangeUnit = showGapRatio ? displayUnit(gapRatio.unit, null) : unitOfMeasure;
  const widths = useMemo(
    () => rangeRows.map((r) => intervalWidth(r.low, r.high)).filter((w): w is number => w !== null),
    [rangeRows],
  );
  const wScale = useMemo(() => widthScale(widths), [widths]);

  const layers = useMemo(() => {
    if (!units) return { values: [] as MapLayer[], widths: [] as MapLayer[] };
    const byUnit = new Map(rows.map((r) => [r.unit_id, r]));
    const rangeByUnit = new Map(rangeRows.map((r) => [r.unit_id, r]));
    const describe = (f: Feature, row: Row | undefined, unit: string) => {
      if (!row) return `${String(f.id)}: ${t("results.not_reported")}`;
      const text = intervalText(t, lang, row.median, row.low, row.high, unit);
      const warn = row.edge_effect_warning ? ` ⚠ ${t("results.edge_effect")}` : "";
      return `${row.unit_name}: ${text}${warn}`;
    };
    const layer = (
      id: string,
      shown: Map<string, Row>,
      fill: (r: Row) => string,
      tip: (f: Feature) => string,
    ): MapLayer => ({
      id,
      data: units,
      style: (f: Feature) => {
        const row = shown.get(String(f.id));
        return resultStyle(!!row, row?.edge_effect_warning === true, row ? fill(row) : "");
      },
      tooltip: tip,
      onSelect: (f: Feature) => {
        if (byUnit.has(String(f.id))) onSelect(String(f.id));
      },
    });
    const over: MapLayer[] = [
      ...(quality
        ? [{ id: "quality", data: units, style: qualityOverlay, interactive: false }]
        : []),
      ...contextLayers(edges, facilities, selection.service, context, closed, nodes),
      // The selected unit's outline; for a travel time also its route, with the scenario, as the
      // map shows the run with its scenario (#254). There are no routes for other indicators.
      ...routeLayers(units, edges, facilities, selectedUnit, route ?? null),
    ];
    return {
      values: [
        layer(
          "results",
          byUnit,
          (r) => scaleColour(scale, r.median),
          (f) => describe(f, byUnit.get(String(f.id)), unitOfMeasure),
        ),
        ...over,
      ],
      widths: [
        layer(
          "widths",
          rangeByUnit,
          (r) => scaleColour(wScale, intervalWidth(r.low, r.high)),
          (f) => {
            const row = rangeByUnit.get(String(f.id));
            const text = describe(f, row, rangeUnit);
            const width = row ? intervalWidth(row.low, row.high) : null;
            return width === null
              ? text
              : `${text} · ${t("results.width", { interval, value: num(width, lang) })}`;
          },
        ),
        ...over,
      ],
    };
  }, [
    units,
    rows,
    rangeRows,
    rangeUnit,
    scale,
    wScale,
    quality,
    context,
    edges,
    closed,
    nodes,
    facilities,
    selection.service,
    unitOfMeasure,
    interval,
    lang,
    t,
    route,
    selectedUnit,
    onSelect,
  ]);

  const name = label(t, "indicator", selection.indicator);
  const marks = {
    quality,
    context,
    route: route !== undefined && selectedUnit !== "",
    selected: selectedUnit !== "",
  };
  const basemap = config?.basemap ?? "blank";
  return (
    <div className={options.uncertainty ? "compare-grid" : ""}>
      <div>
        <MapView label={mapLabel} layers={layers.values} basemap={basemap} />
        <ScaleLegend
          testId="value-legend"
          title={
            isProbability(indicator)
              ? t("legend.probability_title", { indicator: name })
              : t("legend.value_title", { indicator: name, unit: legendUnit(t, unitOfMeasure) })
          }
          scale={scale}
          {...marks}
          closedRoads={context && closed.size > 0}
          read={readText(t, selection.indicator, indicator?.better, serviceName)}
          ends={scaleEnds(t, selection.indicator, indicator?.better)}
        />
      </div>
      {options.uncertainty && (
        <div data-testid="uncertainty-map">
          <h3>{t("results.uncertainty_title", { interval })}</h3>
          {canChoose && (
            <label>
              {t("uncertainty.range_of")}{" "}
              <select
                value={ownRange ? "own" : "ratio"}
                onChange={(e) => {
                  setOwnRange(e.target.value === "own");
                }}
              >
                <option value="ratio">{label(t, "indicator", GAP_RATIO)}</option>
                <option value="own">{name}</option>
              </select>
            </label>
          )}
          <MapView
            label={t("results.uncertainty_map_label")}
            layers={layers.widths}
            basemap={basemap}
          />
          <ScaleLegend
            testId="uncertainty-legend"
            title={t("legend.uncertainty_title", {
              interval,
              indicator: label(t, "indicator", rangeIndicator),
              unit: legendUnit(t, rangeUnit),
            })}
            scale={wScale}
            {...marks}
          />
          <UncertaintyWords rows={rangeRows} unit={rangeUnit} />
        </div>
      )}
    </div>
  );
}
