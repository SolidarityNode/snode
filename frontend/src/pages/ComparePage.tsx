import type { Feature, FeatureCollection } from "geojson";
import { Fragment, useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { api, getCatalog, getLayer, unwrap, type Schemas } from "../api/client";
import { useSession } from "../app/session";
import { DiagnosticBanner } from "../components/DiagnosticBanner";
import { ErrorMessage } from "../components/ErrorMessage";
import { IntervalValue } from "../components/IntervalValue";
import { Legend } from "../components/Legend";
import { MapOptions, type MapOptionsValue } from "../components/MapOptions";
import { ResultSelectors } from "../components/ResultSelectors";
import { ScaleLegend } from "../components/ScaleLegend";
import { ALL_RESIDENTS, defaultSelection, type Selection } from "../components/selection";
import {
  legendUnit,
  displayUnit,
  changeText,
  intervalLabel,
  intervalText,
  isProbability,
  label,
  measure,
  num,
  phraseText,
  readText,
  scaleEnds,
} from "../components/labels";
import { useT } from "../i18n/context";
import { closedRoads } from "../components/closedRoads";
import { ColourMark } from "../components/ColourMark";
import { ChangeCauses } from "../components/ChangeCauses";
import { runName } from "../components/runName";
import { contextLayers, routeLayers } from "../map/contextLayers";
import { meaningOf, whoTravels, type MeaningContext } from "../components/meaning";
import { ResultWords, type WordsItem } from "../components/ResultWords";
import { SelectedUnit } from "../components/SelectedUnit";
import { useSelectedUnit } from "../components/useSelectedUnit";
import { UnitRoutePanel } from "../components/UnitRoute";
import { routeMode, usePlace, useUnitRoutes } from "../components/routes";
import { MapView, type MapLayer } from "../map/MapView";
import {
  COLOURS,
  MIDDLE,
  differenceColour,
  differenceColours,
  intervalWidth,
  qualityOverlay,
  resultStyle,
  scaleColour,
  valueScale,
  widthScale,
} from "../map/styles";
import { serverText } from "../i18n/server";

type Row = Schemas["CompareRow"];

export function ComparePage() {
  const { t, lang } = useT();
  const { runId = "" } = useParams();
  const [search] = useSearchParams();
  const other = search.get("with");
  const { config } = useSession();
  const [data, setData] = useState<Schemas["CompareOut"] | null>(null);
  const [edges, setEdges] = useState<FeatureCollection | null>(null);
  const [facilityLayer, setFacilityLayer] = useState<FeatureCollection | null>(null);
  const [closedA, setClosedA] = useState<Set<string>>(new Set());
  const [closedB, setClosedB] = useState<Set<string>>(new Set());
  const [nodes, setNodes] = useState<FeatureCollection | null>(null);
  const [units, setUnits] = useState<FeatureCollection | null>(null);
  const [catalog, setCatalog] = useState<Schemas["CatalogOut"] | null>(null);
  const [selection, setSelection] = useState<Selection | null>(null);
  // The spatial unit selected on a map or in the table (#267), whose routes are shown (#254).
  const { unit: selectedUnit, setUnit, selectOnMap, tableRef, rowProps } = useSelectedUnit();
  const [error, setError] = useState<unknown>(null);
  const [options, setOptions] = useState<MapOptionsValue>({
    uncertainty: false,
    quality: false,
    context: true,
  });

  useEffect(() => {
    unwrap(
      api.GET("/runs/{run_id}/compare", {
        params: { path: { run_id: runId }, query: other ? { with: other } : {} },
      }),
    )
      .then(async (c) => {
        const [u, cat, e, f, ca, cb, n] = await Promise.all([
          getLayer(c.run_a.data_version_id, "spatial_units"),
          getCatalog(c.run_a.data_version_id),
          getLayer(c.run_a.data_version_id, "network_edges").catch(() => null),
          getLayer(c.run_a.data_version_id, "facilities").catch(() => null),
          closedRoads(c.run_a.scenario_id, c.run_a.scenario_version),
          closedRoads(c.run_b.scenario_id, c.run_b.scenario_version),
          getLayer(c.run_a.data_version_id, "network_nodes").catch(() => null),
        ]);
        setNodes(n);
        setEdges(e);
        setFacilityLayer(f);
        setClosedA(ca);
        setClosedB(cb);
        setData(c);
        setUnits(u);
        setCatalog(cat);
        setSelection(defaultSelection(cat, c.run_a.indicators, c.run_a.all_residents));
      })
      .catch(setError);
  }, [runId, other]);

  const rows = useMemo<Row[]>(
    () =>
      data && selection
        ? data.rows.filter(
            (r) =>
              r.group_id === selection.group &&
              r.service_id === selection.service &&
              r.indicator === selection.indicator,
          )
        : [],
    [data, selection],
  );

  const indicator = data?.run_a.indicators.find((i) => i.id === selection?.indicator);
  const unit = displayUnit(
    indicator?.unit ?? "",
    catalog?.services.find((s) => s.service_id === selection?.service)?.service_unit,
  );
  // Interval names per run; the shared one only when both runs use the same quantile levels.
  const { interval, intervalA, intervalB } = useMemo(() => {
    const levelsA = data?.run_a.interval_quantiles;
    const levelsB = data?.run_b.interval_quantiles;
    const same = JSON.stringify(levelsA) === JSON.stringify(levelsB);
    const shared = intervalLabel(t, lang, same ? levelsA : null);
    return {
      interval: shared,
      intervalA: intervalLabel(t, lang, levelsA),
      intervalB: intervalLabel(t, lang, levelsB),
    };
  }, [data, lang, t]);
  const probability = isProbability(indicator);
  // One scale for both maps, built from the values of A and B together (and one legend).
  const scale = useMemo(
    () =>
      valueScale(
        rows.flatMap((r) => [r.a.median, r.b.median]).filter((v): v is number => v !== null),
        probability,
        indicator?.better,
      ),
    [rows, probability, indicator?.better],
  );
  const wScale = useMemo(
    () =>
      widthScale(
        rows
          .flatMap((r) => [intervalWidth(r.a.low, r.a.high), intervalWidth(r.b.low, r.b.high)])
          .filter((w): w is number => w !== null),
      ),
    [rows],
  );
  // Each map with its own run: A with run A's scenario, B with run B's (#254).
  const mode = routeMode(selection?.indicator ?? "");
  const routesA = useUnitRoutes(data?.run_a.id, selection?.service ?? "", mode);
  const routesB = useUnitRoutes(data?.run_b.id, selection?.service ?? "", mode);
  const place = usePlace();
  const maxAbs = Math.max(0, ...rows.map((r) => Math.abs(r.difference ?? 0)));

  const layers = useMemo(() => {
    if (!units) return { a: [], b: [], diff: [] };
    const byUnit = new Map(rows.map((r) => [r.unit_id, r]));
    const quality: MapLayer[] = options.quality
      ? [{ id: "quality", data: units, style: qualityOverlay, interactive: false }]
      : [];
    // Each map shows the roads its own run closes; the difference map shows those of both.
    const context = (closed: ReadonlySet<string>) =>
      contextLayers(edges, facilityLayer, selection?.service ?? "", options.context, closed, nodes);
    const make = (
      id: string,
      fill: (r: Row) => string,
      tip: (r: Row) => string,
      closed: ReadonlySet<string>,
      route: MapLayer[] = [],
    ): MapLayer[] => [
      {
        id,
        data: units,
        style: (f: Feature) => {
          const r = byUnit.get(String(f.id));
          return resultStyle(!!r, r?.edge_effect_warning === true, r ? fill(r) : "");
        },
        tooltip: (f: Feature) => {
          const r = byUnit.get(String(f.id));
          return r ? `${r.unit_name}, ${tip(r)}` : `${String(f.id)}: ${t("results.not_reported")}`;
        },
        onSelect: (f: Feature) => {
          if (byUnit.has(String(f.id))) selectOnMap(String(f.id));
        },
      },
      ...quality,
      ...context(closed),
      ...route,
    ];
    // The selected unit's outline, and its route when a travel time is shown (else no routes).
    const routeOf = (routes: typeof routesA): MapLayer[] =>
      routeLayers(
        units,
        edges,
        facilityLayer,
        selectedUnit,
        routes?.get(selectedUnit)?.scenario ?? null,
      );
    const side = (pick: (r: Row) => Row["a"]) => ({
      fill: (r: Row) =>
        options.uncertainty
          ? scaleColour(wScale, intervalWidth(pick(r).low, pick(r).high))
          : scaleColour(scale, pick(r).median),
      tip: (r: Row) => intervalText(t, lang, pick(r).median, pick(r).low, pick(r).high, unit),
    });
    const a = side((r) => r.a);
    const b = side((r) => r.b);
    return {
      a: make("a", a.fill, a.tip, closedA, routeOf(routesA)),
      b: make("b", b.fill, b.tip, closedB, routeOf(routesB)),
      diff: make(
        "diff",
        (r) =>
          r.difference === null ? "" : differenceColour(r.difference, maxAbs, indicator?.better),
        (r) => `${t("compare.col_diff")}: ${changeText(t, lang, r, unit, indicator?.better)}`,
        new Set([...closedA, ...closedB]),
        // The difference map outlines the unit only: its route differs between A and B.
        routeLayers(units, null, null, selectedUnit, null),
      ),
    };
  }, [
    units,
    rows,
    scale,
    wScale,
    maxAbs,
    options,
    edges,
    facilityLayer,
    closedA,
    closedB,
    nodes,
    selection?.service,
    unit,
    lang,
    t,
    indicator?.better,
    routesA,
    routesB,
    selectedUnit,
    selectOnMap,
  ]);

  if (!data || !catalog || !selection) {
    return (
      <section>
        <h2>{t("compare.title")}</h2>
        <ErrorMessage error={error} />
        {!error && <p role="status">{t("common.loading")}</p>}
        <Link to={`/runs/${runId}`}>{t("compare.back")}</Link>
      </section>
    );
  }

  const indicatorName = label(t, "indicator", selection.indicator);
  // The unit of measure in words («λεπτά», not "min"; docs/i18n/phrasebook.md).
  const unitWords = legendUnit(t, unit);
  const serviceName =
    catalog.services.find((s) => s.service_id === selection.service)?.name ?? selection.service;
  // The ends of the difference legend in words: "shorter time in A than in B (by up to 6 min)
  // (better)"; no better or worse for an indicator without a direction (#252).
  const ends = scaleEnds(t, selection.indicator, indicator?.better);
  // The title of the difference map says what it shows, in the indicator's direction (#252).
  const directional = indicator?.better === "lower" || indicator?.better === "higher";
  const diffTitle = directional ? t("compare.map_diff_better") : t("compare.map_diff_none");
  const diffEnd = (negative: boolean): string => {
    const words = t("legend.diff_end", {
      words: negative ? ends.lowWords : ends.highWords,
      value: `${num(maxAbs, lang)} ${measure(t, unit)}`.trim(),
    });
    const better = indicator?.better;
    if (better !== "lower" && better !== "higher") return words;
    const good = negative === (better === "lower");
    return t(good ? "legend.end_better" : "legend.end_worse", { words });
  };
  const basemap = config?.basemap ?? "blank";
  // The selected unit's nearest facility in B and in A, in words (#254).
  const routeSentence = (): string | null => {
    const a = routesA?.get(selectedUnit);
    const b = routesB?.get(selectedUnit);
    if (!a || !b || !mode) return null;
    return t("route.compare", {
      unit: rows.find((r) => r.unit_id === selectedUnit)?.unit_name ?? selectedUnit,
      service: serviceName,
      nameA: runName(t, data.run_a),
      nameB: runName(t, data.run_b),
      b: place(b.scenario),
      a: place(a.scenario, b.scenario),
      mode: label(t, "mode", mode),
    });
  };

  const groupName =
    selection.group === ALL_RESIDENTS
      ? t("results.all_residents")
      : (catalog.groups.find((g) => g.group_id === selection.group)?.name ?? selection.group);
  const selectedRow = rows.find((r) => r.unit_id === selectedUnit);
  const context: MeaningContext = {
    indicator: selection.indicator,
    group: selection.group,
    groupName,
    serviceName,
    serviceUnit: catalog.services.find((s) => s.service_id === selection.service)?.service_unit,
    travels: whoTravels(data.rows, selection.service),
  };
  // The values of A and B in words (#267), once when both read the same; the diagnostic
  // indicators keep their phrase for the change (#162).
  const wordsOf = (r: Row): WordsItem[] => {
    const a = meaningOf(t, lang, context, r.unit_name, r.a.median);
    const b = meaningOf(t, lang, context, r.unit_name, r.b.median);
    if (a && a.text === b?.text) return [{ label: t("compare.sides_both"), meaning: a }];
    return [
      { label: t("compare.side_a"), meaning: a },
      { label: t("compare.side_b"), meaning: b },
    ];
  };
  const changeOf = (r: Row): WordsItem => {
    const text = phraseText(t, lang, selection.indicator, r.difference, unit, serviceName);
    return { label: t("compare.side_diff"), meaning: text ? { text, unitNote: null } : null };
  };

  return (
    <section aria-labelledby="compare-title">
      <h2 id="compare-title">{t("compare.title")}</h2>
      {(data.run_a.diagnostic || data.run_b.diagnostic) && <DiagnosticBanner />}
      <p className={data.cross_data_version ? "banner banner--warning" : ""} role="note">
        {data.cross_data_version
          ? t("compare.cross", { label: serverText(t, data.label) })
          : serverText(t, data.label)}
      </p>
      <p>
        {t("compare.a", {
          name: runName(t, data.run_a),
          version: data.run_a.package_version,
        })}{" "}
        ·{" "}
        {t("compare.b", {
          name: runName(t, data.run_b),
          version: data.run_b.package_version,
        })}{" "}
        · <Link to={`/runs/${data.run_a.id}`}>{t("compare.back")}</Link>
      </p>
      {(data.run_a.w_form === "cutoff" || data.run_b.w_form === "cutoff") && (
        <p className="banner banner--warning" role="note" data-testid="compare-weight-form">
          {data.run_a.w_form === data.run_b.w_form
            ? t("compare.weight_form_both")
            : data.other_differences.length === 0
              ? t("compare.weight_form_differs")
              : t("compare.weight_form_mixed", {
                  what: data.other_differences.map((d) => label(t, "compare.other", d)).join(", "),
                })}
        </p>
      )}
      <ResultSelectors
        catalog={catalog}
        indicators={data.run_a.indicators}
        value={selection}
        onChange={setSelection}
        allResidents={data.run_a.all_residents}
      />
      <DifferenceLine data={data} rows={rows} />
      <MapOptions value={options} onChange={setOptions} />
      <div className="compare-grid">
        <div>
          <h3>{t("compare.map_a", { name: runName(t, data.run_a) })}</h3>
          <MapView
            label={t("compare.map_a", { name: runName(t, data.run_a) })}
            layers={layers.a}
            basemap={basemap}
            height={300}
          />
        </div>
        <div>
          <h3>{t("compare.map_b", { name: runName(t, data.run_b) })}</h3>
          <MapView
            label={t("compare.map_b", { name: runName(t, data.run_b) })}
            layers={layers.b}
            basemap={basemap}
            height={300}
          />
        </div>
        <div>
          <h3>{diffTitle}</h3>
          <MapView
            label={`${diffTitle}: ${t("compare.map_diff")}`}
            layers={layers.diff}
            basemap={basemap}
            height={300}
          />
          {directional && <p className="muted">{t("compare.map_diff_note")}</p>}
        </div>
      </div>
      <SelectedUnit
        unitName={selectedRow?.unit_name ?? null}
        lens={`${indicatorName} · ${groupName} · ${serviceName}`}
        values={
          selectedRow
            ? [
                {
                  label: `${t("compare.side_a")} (${runName(t, data.run_a)})`,
                  value: selectedRow.a.median,
                  low: selectedRow.a.low,
                  high: selectedRow.a.high,
                  interval: intervalA,
                },
                {
                  label: `${t("compare.side_b")} (${runName(t, data.run_b)})`,
                  value: selectedRow.b.median,
                  low: selectedRow.b.low,
                  high: selectedRow.b.high,
                  interval: intervalB,
                },
              ]
            : []
        }
        unit={unit}
        difference={
          selectedRow && selectedRow.difference !== null
            ? {
                label: t("compare.map_diff"),
                text: changeText(t, lang, selectedRow, unit, indicator?.better),
              }
            : null
        }
      >
        {selectedRow && (
          <ResultWords
            items={
              wordsOf(selectedRow).some((w) => w.meaning)
                ? wordsOf(selectedRow)
                : [changeOf(selectedRow)]
            }
          />
        )}
      </SelectedUnit>
      {mode && (
        <UnitRoutePanel
          units={rows.map((r) => ({ id: r.unit_id, name: r.unit_name }))}
          value={selectedUnit}
          onChange={setUnit}
          serviceName={serviceName}
          mode={mode}
          sentence={routeSentence()}
          note={t("route.compare_note")}
        />
      )}
      <div className="legend-columns">
        <div>
          <ScaleLegend
            testId="shared-legend"
            title={
              options.uncertainty
                ? t("compare.legend_shared_width", {
                    indicator: indicatorName,
                    unit: unitWords,
                    interval,
                  })
                : probability
                  ? t("compare.legend_shared_probability", { indicator: indicatorName })
                  : t("compare.legend_shared", { indicator: indicatorName, unit: unitWords })
            }
            scale={options.uncertainty ? wScale : scale}
            quality={options.quality}
            context={options.context}
            closedRoads={options.context && closedA.size + closedB.size > 0}
            route={mode !== null && selectedUnit !== ""}
            selected={selectedUnit !== ""}
            read={
              options.uncertainty
                ? undefined
                : readText(t, selection.indicator, indicator?.better, serviceName)
            }
            ends={options.uncertainty ? undefined : ends}
          />
          {!options.uncertainty && (
            <p className="muted">{t("legend.central_value_note", { interval })}</p>
          )}
        </div>
        <div>
          <Legend
            title={t("compare.legend_diff", { unit: unitWords })}
            items={[
              { colour: differenceColours(indicator?.better)[0] ?? MIDDLE, label: diffEnd(true) },
              { colour: MIDDLE, label: t("compare.no_difference") },
              { colour: differenceColours(indicator?.better)[6] ?? MIDDLE, label: diffEnd(false) },
              { colour: "#ffffff", outline: COLOURS.purple, label: t("legend.edge_effect") },
            ]}
          />
          {indicator?.better !== "lower" && indicator?.better !== "higher" && (
            <p className="legend__read">{t("legend.diff_size")}</p>
          )}
        </div>
      </div>
      {!data.run_a.is_baseline && data.run_b.is_baseline && (
        // Why the supply changes: the scenario run against the current situation (OQ-60).
        <ChangeCauses
          runId={data.run_a.id}
          group={selection.group}
          service={selection.service}
          units={rows.map((r) => ({ id: r.unit_id, name: r.unit_name }))}
          serviceUnit={
            catalog.services.find((s) => s.service_id === selection.service)?.service_unit
          }
          serviceName={serviceName}
        />
      )}
      <p className="muted">{t("selected.table_hint")}</p>
      <div className="table-scroll" tabIndex={0}>
        <table data-testid="compare-table" ref={tableRef}>
          <caption>
            {t("results.table_caption", {
              indicator: label(t, "indicator", selection.indicator),
              group: groupName,
              service: serviceName,
              unit_plural: label(t, "unit_type", `${data.run_a.unit_type}_plural`),
            })}
          </caption>
          <thead>
            <tr>
              <th scope="col">{t("results.unit")}</th>
              <th scope="col">
                {t("compare.col_a", {
                  interval: intervalA,
                  name: runName(t, data.run_a),
                })}
              </th>
              <th scope="col">
                {t("compare.col_b", {
                  interval: intervalB,
                  name: runName(t, data.run_b),
                })}
              </th>
              <th scope="col">{t("compare.col_diff")}</th>
              <th scope="col">{t("results.warnings")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.unit_id} {...rowProps(r.unit_id)}>
                <th scope="row">{r.unit_name}</th>
                <td>
                  {r.changed ? (
                    <strong data-testid="scenario-value">
                      <ColourMark
                        colour={differenceColour(r.difference ?? 0, maxAbs, indicator?.better)}
                      />
                      <IntervalValue
                        value={r.a.median}
                        low={r.a.low}
                        high={r.a.high}
                        unit={unit}
                        interval={intervalA}
                      />
                    </strong>
                  ) : (
                    <IntervalValue
                      value={r.a.median}
                      low={r.a.low}
                      high={r.a.high}
                      unit={unit}
                      interval={intervalA}
                    />
                  )}
                </td>
                <td>
                  <IntervalValue
                    value={r.b.median}
                    low={r.b.low}
                    high={r.b.high}
                    unit={unit}
                    interval={intervalB}
                  />
                </td>
                {/* In words, as on the run page: "+36 min (worse)" (#252). */}
                <td>{changeText(t, lang, r, unit, indicator?.better)}</td>
                <td>
                  <ResultWords items={wordsOf(r)} />
                  {closedA.size > 0 &&
                    selection.indicator.startsWith("travel_time") &&
                    (r.difference ?? 0) > 1e-9 && (
                      <p className="note" data-testid="closed-note">
                        {t("results.note_closed_road", {
                          unit: r.unit_name,
                          roads: [...closedA].sort().join(", "),
                        })}
                      </p>
                    )}
                  {r.edge_effect_warning ? `⚠ ${t("results.edge_effect")}` : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/**
 * One line on how the differences were taken (ADR 0017, "Differences"; #43): in each draw, or
 * between the two most likely values, with what keeps the draws from being paired. Nothing for
 * exact values.
 */
function DifferenceLine({ data, rows }: { data: Schemas["CompareOut"]; rows: Row[] }) {
  const { t } = useT();
  const kind = rows.find((r) => r.difference_kind != null)?.difference_kind;
  if (kind !== "draws" && kind !== "medians") return null;
  const settings = data.not_paired.filter(
    (d) => d !== "samples_deleted" && d !== "samples_damaged" && d !== "earlier_run",
  );
  const [first] = data.not_paired;
  const why =
    settings.length > 0
      ? t("compare.why.settings", {
          what: settings.map((d) => label(t, "compare.other", d)).join(", "),
        })
      : label(t, "compare.why", first);
  const deleted =
    first === "samples_deleted"
      ? [
          { side: t("compare.side_a"), run: data.run_a },
          { side: t("compare.side_b"), run: data.run_b },
        ].filter(({ run }) => run.samples_state !== "available")
      : [];
  return (
    <p className="muted" role="note" data-testid="compare-difference-note">
      {kind === "draws" ? t("compare.difference_draws") : t("compare.difference_medians", { why })}
      {deleted.map(({ side, run }, i) => (
        <Fragment key={side}>
          {i > 0 ? ", " : " "}
          <Link to={`/runs/${run.id}`}>
            {side}, {runName(t, run)}
          </Link>
        </Fragment>
      ))}
    </p>
  );
}
