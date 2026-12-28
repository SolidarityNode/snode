import type { FeatureCollection } from "geojson";
import { useEffect, useMemo, useRef, useState } from "react";

import { getCatalog, getLayer, type Schemas } from "../api/client";
import { useT } from "../i18n/context";
import { serverText } from "../i18n/server";
import { DiagnosticBanner } from "./DiagnosticBanner";
import { carTimeDefaults, notComputedGroups } from "./diagnostics";
import { DifferenceNote } from "./DifferenceNote";
import { ErrorMessage } from "./ErrorMessage";
import { changeText, displayUnit, intervalLabel, label, num } from "./labels";
import { MapOptions, type MapOptionsValue } from "./MapOptions";
import { meaningOf, whoTravels, type MeaningContext } from "./meaning";
import { ResultMaps, type ResultPlaces } from "./ResultMaps";
import { ResultSelectors } from "./ResultSelectors";
import { ResultsTable } from "./ResultsTable";
import { ResultWords, type WordsItem } from "./ResultWords";
import { SelectedUnit } from "./SelectedUnit";
import { ALL_RESIDENTS, defaultSelection, type Selection } from "./selection";
import type { Preview, ScenarioPreview } from "./useScenarioPreview";
import { useSelectedUnit } from "./useSelectedUnit";
import { useValueScale } from "./useValueScale";
import { WalkingSlopeNote } from "./WalkingSlopeNote";

type Row = Schemas["ResultRow"];

/**
 * The preview of the changes in the scenario editor (#157; OQ-61): what a run of them would give,
 * without saving. It always says that it is a preview, with how many draws it was computed, and
 * whether something changed since. Display only: every number comes from the API.
 */
export function PreviewPanel({ state }: { state: ScenarioPreview }) {
  const { t, lang } = useT();
  const { preview, results, outdated, starting, error, discard } = state;
  // Kept here, so that the next preview shows the same indicator, group and service.
  const [chosen, setChosen] = useState<Selection | null>(null);
  const [options, setOptions] = useState<MapOptionsValue>({
    uncertainty: false,
    quality: false,
    context: true,
  });
  const panel = useRef<HTMLElement | null>(null);
  const id = preview?.id;
  useEffect(() => {
    if (id) panel.current?.scrollIntoView({ block: "start" });
  }, [id]);

  if (!preview) {
    if (starting) return <p role="status">{t("preview.starting")}</p>;
    return <ErrorMessage error={error} />;
  }
  const active = preview.status === "queued" || preview.status === "running";
  return (
    <section
      ref={panel}
      className="panel"
      aria-labelledby="preview-title"
      data-testid="scenario-preview"
    >
      <h3 id="preview-title">{t("preview.title")}</h3>
      <p className="banner banner--warning" role="note" data-testid="preview-label">
        {t("preview.label")}
      </p>
      {preview.diagnostic && <DiagnosticBanner />}
      <ErrorMessage error={error} />
      <div role="status">
        {active && (
          <p data-testid="preview-status">
            {preview.status === "queued"
              ? t("preview.waiting")
              : t("preview.running", { value: num(preview.progress, lang) })}
          </p>
        )}
        {outdated.length > 0 && (
          <ul className="banner banner--warning" data-testid="preview-outdated">
            {outdated.map((reason) => (
              <li key={reason}>{t(`preview.outdated_${reason}`)}</li>
            ))}
          </ul>
        )}
      </div>
      {active && (
        <progress max={100} value={preview.progress} aria-label={t("preview.progress_label")} />
      )}
      {preview.status === "failed" && (
        <p role="alert" className="error">
          {t("preview.failed", { error: serverText(t, preview.error ?? "") })}
        </p>
      )}
      <p>
        <button type="button" onClick={discard}>
          {active ? t("preview.cancel") : t("preview.close")}
        </button>
      </p>
      {results && (
        <PreviewResults
          preview={preview}
          rows={results}
          body={state.body}
          chosen={chosen}
          onChoose={setChosen}
          options={options}
          onOptions={setOptions}
        />
      )}
    </section>
  );
}

const NO_PLACES: ResultPlaces = { units: null, facilities: null, edges: null, nodes: null };

/** The map and the table of a finished preview, as on the page of a run. */
function PreviewResults({
  preview,
  rows,
  body,
  chosen,
  onChoose,
  options,
  onOptions,
}: {
  preview: Preview;
  rows: Row[];
  body: Schemas["ScenarioBody"] | null;
  /** What the user chose to see, or `null` for the first view. */
  chosen: Selection | null;
  onChoose: (selection: Selection) => void;
  options: MapOptionsValue;
  onOptions: (options: MapOptionsValue) => void;
}) {
  const { t, lang } = useT();
  const [places, setPlaces] = useState(NO_PLACES);
  const [catalog, setCatalog] = useState<Schemas["CatalogOut"] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const { unit: selectedUnit, selectOnMap, tableRef, rowProps } = useSelectedUnit();

  const dataVersion = preview.data_version_id;
  useEffect(() => {
    let left = false;
    const optional = (layer: string): Promise<FeatureCollection | null> =>
      getLayer(dataVersion, layer).catch(() => null);
    Promise.all([
      getLayer(dataVersion, "spatial_units"),
      getCatalog(dataVersion),
      optional("facilities"),
      optional("network_edges"),
      optional("network_nodes"),
    ])
      .then(([units, c, facilities, edges, nodes]) => {
        if (left) return;
        setPlaces({ units, facilities, edges, nodes });
        setCatalog(c);
      })
      .catch(setError);
    return () => {
      left = true;
    };
  }, [dataVersion]);

  const { indicators, all_residents: allResidents, diagnostics } = preview;
  const selection = useMemo(
    () =>
      // Another data version can bring another model, without the indicator chosen before.
      chosen &&
      indicators.some((i) => i.id === chosen.indicator) &&
      (allResidents || chosen.group !== ALL_RESIDENTS)
        ? chosen
        : catalog && defaultSelection(catalog, indicators, allResidents),
    [chosen, catalog, indicators, allResidents],
  );
  const visible = useMemo(
    () =>
      rows.filter(
        (r) =>
          r.group_id === selection?.group &&
          r.service_id === selection.service &&
          r.indicator === selection.indicator,
      ),
    [rows, selection],
  );
  const indicator = indicators.find((i) => i.id === selection?.indicator);
  const scale = useValueScale(visible, indicator);
  const closed = useMemo(() => new Set(body?.closed_edges?.edge_ids ?? []), [body]);
  const quality = useMemo(
    () =>
      new Map(
        (places.units?.features ?? []).map((f) => [
          String(f.id),
          (f.properties as { quality?: string } | null)?.quality ?? "",
        ]),
      ),
    [places.units],
  );
  const service = selection?.service;
  const disabledGroups = useMemo(
    () => notComputedGroups(t, diagnostics, catalog, places.units, service),
    [diagnostics, catalog, places.units, service, t],
  );

  if (error) return <ErrorMessage error={error} />;
  if (!catalog || !selection) return <p role="status">{t("common.loading")}</p>;

  const found = catalog.services.find((s) => s.service_id === selection.service);
  const serviceName = found?.name ?? selection.service;
  const groupName =
    selection.group === ALL_RESIDENTS
      ? t("results.all_residents")
      : (catalog.groups.find((g) => g.group_id === selection.group)?.name ?? selection.group);
  const unitOfMeasure = displayUnit(indicator?.unit ?? "", found?.service_unit);
  const interval = intervalLabel(t, lang, preview.interval_quantiles);
  const context: MeaningContext = {
    indicator: selection.indicator,
    group: selection.group,
    groupName,
    serviceName,
    serviceUnit: found?.service_unit,
    travels: whoTravels(rows, selection.service),
  };
  const wordsOf = (r: Row): WordsItem | null => {
    const meaning = meaningOf(t, lang, context, r.unit_name, r.median);
    return meaning && { label: t("results.value"), meaning };
  };
  const selectedRow = visible.find((r) => r.unit_id === selectedUnit);
  const selectedWords = selectedRow ? wordsOf(selectedRow) : null;
  const carDefaults = carTimeDefaults(t, diagnostics);
  const recordedOnly = (diagnostics?.recorded_only as string[] | undefined) ?? [];
  // The names of the spatial units with an edge-effect warning (OQ-28).
  const atTheEdge = [
    ...new Set(rows.filter((r) => r.edge_effect_warning).map((r) => r.unit_name)),
  ].sort();
  const disabled = disabledGroups.get(selection.group);

  return (
    <div data-testid="preview-results">
      <p data-testid="preview-draws">
        {t("preview.draws", {
          draws: num(preview.n_samples, lang),
          seed: preview.seed,
          data: preview.package_version,
        })}
      </p>
      <ResultSelectors
        catalog={catalog}
        indicators={indicators}
        value={selection}
        onChange={onChoose}
        allResidents={allResidents}
        disabledGroups={disabledGroups}
      />
      {allResidents && <p className="muted">{t("results.groups_note")}</p>}
      {carDefaults && (
        <p className="banner banner--warning" role="note">
          {t("results.car_time_defaults", { what: carDefaults })}
        </p>
      )}
      <WalkingSlopeNote diagnostics={diagnostics} />
      {disabled !== undefined && (
        <p className="banner banner--warning" role="note">
          {t("results.group_disabled", { group: groupName, reason: disabled })}
        </p>
      )}
      {atTheEdge.length > 0 && (
        <p className="banner banner--warning" role="note">
          {t("results.edge_effect_units", { units: atTheEdge.join(", ") })}
        </p>
      )}
      <MapOptions value={options} onChange={onOptions} />
      <ResultMaps
        mapLabel={t("preview.map_label")}
        rows={visible}
        allRows={rows}
        indicators={indicators}
        selection={selection}
        serviceName={serviceName}
        indicator={indicator}
        unitOfMeasure={unitOfMeasure}
        interval={interval}
        scale={scale}
        places={places}
        closed={closed}
        options={options}
        selectedUnit={selectedUnit}
        onSelect={selectOnMap}
      />
      <p className="muted">{t("legend.central_value_note", { interval })}</p>
      <SelectedUnit
        unitName={selectedRow?.unit_name ?? null}
        lens={`${label(t, "indicator", selection.indicator)} · ${groupName} · ${serviceName}`}
        values={
          selectedRow
            ? [
                {
                  label: t("results.value"),
                  value: selectedRow.median,
                  low: selectedRow.low,
                  high: selectedRow.high,
                  interval,
                },
                ...(selectedRow.baseline === null
                  ? []
                  : [
                      {
                        label: t("results.before"),
                        value: selectedRow.baseline,
                        low: selectedRow.baseline_low,
                        high: selectedRow.baseline_high,
                        interval,
                      },
                    ]),
              ]
            : []
        }
        unit={unitOfMeasure}
        difference={
          selectedRow && selectedRow.difference !== null
            ? {
                label: t("results.changed"),
                text: changeText(t, lang, selectedRow, unitOfMeasure, indicator?.better),
              }
            : null
        }
      >
        {selectedWords && <ResultWords items={[selectedWords]} />}
      </SelectedUnit>
      <DifferenceNote rows={visible} />
      <p className="muted">{t("selected.table_hint")}</p>
      <ResultsTable
        rows={visible}
        selection={selection}
        groupName={groupName}
        serviceName={serviceName}
        unitType="spatial_unit"
        unit={unitOfMeasure}
        interval={interval}
        better={indicator?.better}
        quality={quality}
        scale={scale}
        closed={closed}
        withScenario
        wordsOf={wordsOf}
        tableRef={tableRef}
        rowProps={rowProps}
      />
      {recordedOnly.length > 0 && (
        <>
          <h3>{t("run.recorded_only_title")}</h3>
          <ul data-testid="preview-recorded-only">
            {recordedOnly.map((line) => (
              <li key={line}>{serverText(t, line)}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
