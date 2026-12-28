import type { FeatureCollection } from "geojson";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import {
  ApiError,
  api,
  exportUrl,
  getCatalog,
  getLayer,
  unwrap,
  type Schemas,
} from "../api/client";
import { canEdit, useSession } from "../app/session";
import { DiagnosticBanner } from "../components/DiagnosticBanner";
import { DifferenceNote } from "../components/DifferenceNote";
import { PublicTransportNote } from "../components/PublicTransportNote";
import { reuseState } from "../components/reuse";
import { ReusedNote } from "../components/ReusedNote";
import { SamplesPanel } from "../components/SamplesPanel";
import { MunicipalityTotals } from "../components/MunicipalityTotals";
import { ErrorMessage } from "../components/ErrorMessage";
import { MapOptions, type MapOptionsValue } from "../components/MapOptions";
import { RunStatus } from "../components/RunStatus";
import { ResultMaps } from "../components/ResultMaps";
import { ResultsTable } from "../components/ResultsTable";
import { ResultSelectors } from "../components/ResultSelectors";
import { ALL_RESIDENTS, defaultSelection, type Selection } from "../components/selection";
import {
  displayUnit,
  changeText,
  intervalLabel,
  phraseText,
  intervalText,
  label,
  num,
} from "../components/labels";
import { useT, type Translate } from "../i18n/context";
import { platformText, serverText } from "../i18n/server";
import { closedRoads } from "../components/closedRoads";
import { carTimeDefaults, notComputedGroups } from "../components/diagnostics";
import { meaningOf, whoTravels, type MeaningContext } from "../components/meaning";
import { ResultWords, type WordsItem } from "../components/ResultWords";
import { SelectedUnit } from "../components/SelectedUnit";
import { useSelectedUnit } from "../components/useSelectedUnit";
import { UnitRoutePanel } from "../components/UnitRoute";
import { UnitDetails } from "../components/UnitDetails";
import { ChangeCauses } from "../components/ChangeCauses";
import { WhatIfGuide } from "../components/WhatIfGuide";
import { WalkingSlopeNote } from "../components/WalkingSlopeNote";
import { WeightFormNote } from "../components/WeightFormNote";
import { routeMode, usePlace, useUnitRoutes } from "../components/routes";
import { useValueScale } from "../components/useValueScale";
import { formatDateTime } from "../components/dates";

type Run = Schemas["RunOut"];
type Row = Schemas["ResultRow"];

const FINISHED = new Set(["succeeded", "failed", "cancelled"]);

export function RunPage() {
  const { runId = "" } = useParams();
  // A new run starts from a fresh page: the selection of the previous run (for example all
  // residents, which a diagnostic run has not) must not carry over (#78).
  return <RunView key={runId} />;
}

function RunView() {
  const { t, lang } = useT();
  const { runId = "" } = useParams();
  const navigate = useNavigate();
  const { activeDataVersion: dv, user } = useSession();
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [cancelling, setCancelling] = useState(false);
  const [units, setUnits] = useState<FeatureCollection | null>(null);
  const [facilities, setFacilities] = useState<FeatureCollection | null>(null);
  const [edges, setEdges] = useState<FeatureCollection | null>(null);
  const [closed, setClosed] = useState<Set<string>>(new Set());
  const [nodes, setNodes] = useState<FeatureCollection | null>(null);
  const [catalog, setCatalog] = useState<Schemas["CatalogOut"] | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [changes, setChanges] = useState<Record<string, unknown>[]>([]);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [siblings, setSiblings] = useState<Run[]>([]);
  // The spatial unit selected on the map or in the table (#267), whose route is shown (#254).
  const { unit: selectedUnit, setUnit, selectOnMap, tableRef, rowProps } = useSelectedUnit();
  const [options, setOptions] = useState<MapOptionsValue>({
    uncertainty: false,
    quality: false,
    context: true,
  });

  const load = useCallback(() => {
    unwrap(api.GET("/runs/{run_id}", { params: { path: { run_id: runId } } }))
      .then(setRun)
      .catch(setError);
  }, [runId]);

  useEffect(load, [load]);

  const scenarioId = run?.scenario_id;
  const status = run?.status;
  useEffect(() => {
    if (!scenarioId) return;
    unwrap(api.GET("/runs", { params: { query: { scenario_id: scenarioId } } }))
      .then(setSiblings)
      .catch(setError);
  }, [scenarioId, status]);

  // Follow progress until the run reaches a final state.
  useEffect(() => {
    if (!run || FINISHED.has(run.status)) return;
    const timer = window.setTimeout(load, 1000);
    return () => {
      window.clearTimeout(timer);
    };
  }, [run, load]);

  const succeeded = run?.status === "succeeded";
  useEffect(() => {
    if (!run || !succeeded) return;
    Promise.all([
      getLayer(run.data_version_id, "spatial_units"),
      getCatalog(run.data_version_id),
      // Facility names only make the list of changes readable; it works without them.
      getLayer(run.data_version_id, "facilities").catch(() => null),
      getLayer(run.data_version_id, "network_edges").catch(() => null),
      closedRoads(run.scenario_id, run.scenario_version),
      getLayer(run.data_version_id, "network_nodes").catch(() => null),
      unwrap(api.GET("/runs/{run_id}/results", { params: { path: { run_id: run.id } } })),
      unwrap(
        api.GET("/runs/{run_id}/tables/{name}", {
          params: { path: { run_id: run.id, name: "unit_changes" } },
        }),
      ),
    ])
      .then(([u, c, f, e, cl, n, r, ch]) => {
        setNodes(n);
        setUnits(u);
        setFacilities(f);
        setEdges(e);
        setClosed(cl);
        setCatalog(c);
        setRows(r);
        setChanges(ch);
        setSelection((s) => s ?? defaultSelection(c, run.indicators, run.all_residents));
      })
      .catch(setError);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- load once per succeeded run
  }, [run?.id, succeeded]);

  async function cancel() {
    if (!run) return;
    setCancelling(true);
    try {
      setRun(
        await unwrap(api.POST("/runs/{run_id}/cancel", { params: { path: { run_id: run.id } } })),
      );
    } catch (e) {
      setError(e);
    } finally {
      setCancelling(false);
    }
  }

  async function start(body: Partial<Schemas["RunIn"]>) {
    if (!run) return;
    try {
      const created = await unwrap(
        api.POST("/runs", {
          body: { scenario_id: run.scenario_id, seed: run.seed, force: false, ...body },
        }),
      );
      void navigate(`/runs/${created.id}`, { state: reuseState(created) });
    } catch (e) {
      setError(e);
    }
  }

  /** The latest version of the scenario on the active data, with the same weight form (#81). */
  function rerun() {
    return start(run?.w_form === "cutoff" ? { config: { w_form: "cutoff" } } : {});
  }

  /** The same scenario version, data, seed and draws with the plain cut-off (R10, OQ-43; #81). */
  async function runCutoff() {
    if (!run) return;
    const n = run.config.n_samples;
    await start({
      scenario_version: run.scenario_version,
      data_version_id: run.data_version_id,
      config: { w_form: "cutoff", ...(typeof n === "number" ? { n_samples: n } : {}) },
    });
  }

  const visible = useMemo(
    () =>
      selection
        ? rows.filter(
            (r) =>
              r.group_id === selection.group &&
              r.service_id === selection.service &&
              r.indicator === selection.indicator,
          )
        : [],
    [rows, selection],
  );
  const indicator = run?.indicators.find((i) => i.id === selection?.indicator);
  const unitOfMeasure = displayUnit(
    indicator?.unit ?? "",
    catalog?.services.find((s) => s.service_id === selection?.service)?.service_unit,
  );
  const interval = intervalLabel(t, lang, run?.interval_quantiles);
  const scale = useValueScale(visible, indicator);
  const quality = useMemo(
    () =>
      new Map(
        (units?.features ?? []).map((f) => [String(f.id), String(f.properties?.quality ?? "")]),
      ),
    [units],
  );
  const lowQuality = visible.filter((r) =>
    ["estimated", "open_data"].includes(quality.get(r.unit_id) ?? ""),
  ).length;

  // Groups the run could not compute for the chosen service (ADR 0021), with the reason.
  const disabledGroups = useMemo(
    () => notComputedGroups(t, run?.diagnostics, catalog, units, selection?.service),
    [run?.diagnostics, catalog, units, selection?.service, t],
  );
  const paper1 = run?.indicators.some((i) => i.id === "service_gap_car") ?? false;
  const carDefaults = useMemo(() => carTimeDefaults(t, run?.diagnostics), [run?.diagnostics, t]);

  const mode = routeMode(selection?.indicator ?? "");
  const routes = useUnitRoutes(succeeded ? run.id : undefined, selection?.service ?? "", mode);
  const place = usePlace();

  if (!run && error instanceof ApiError && error.status === 404) {
    return (
      <section aria-labelledby="run-missing-title" data-testid="run-not-found">
        <h2 id="run-missing-title">{t("run.not_found_title")}</h2>
        <p>{t("run.not_found_body")}</p>
        <p>
          <Link className="button" to="/scenarios">
            {t("run.back_to_scenarios")}
          </Link>
        </p>
      </section>
    );
  }

  if (!run) {
    return (
      <section>
        <ErrorMessage error={error} />
        {!error && <p role="status">{t("common.loading")}</p>}
      </section>
    );
  }

  // Interventions recorded without behaviour yet, and new edges the scenario also closes
  // (ADR 0016, OQ-30): listed so nothing is ignored silently.
  const recordedOnly = (run.diagnostics?.recorded_only as string[] | undefined) ?? [];
  // Changes the Paper 1 model applied (#78), and its companion run with the travel times.
  const applied = (run.diagnostics?.scenario_changes as string[] | undefined) ?? [];
  const handCheck = run.diagnostics?.hand_check as
    | Record<
        "baseline" | "scenario",
        {
          available: boolean;
          checked: number;
          passed: number;
          by_mode?: Record<string, number>; // diagnostic-v0 0.2.1 and later
        }
      >
    | undefined;
  const modesChecked = Object.entries(handCheck?.scenario.by_mode ?? {});
  const checkedModes = modesChecked.filter(([, n]) => n > 0).map(([m]) => label(t, "mode", m));
  const uncheckedModes = modesChecked.filter(([, n]) => n === 0).map(([m]) => label(t, "mode", m));
  const changedUnits = changes.filter((c) => (c.details as string[]).length > 0);
  // Names of units, facilities, services and groups, to write changes in words (#162).
  const names = Object.fromEntries<string>([
    ...[...(units?.features ?? []), ...(facilities?.features ?? [])]
      .filter((f) => typeof f.properties?.name === "string")
      .map((f): [string, string] => [String(f.id), String(f.properties?.name)]),
    ...(catalog?.services ?? []).map((s): [string, string] => [s.service_id, s.name]),
    ...(catalog?.groups ?? []).map((g): [string, string] => [g.group_id, g.name]),
    [ALL_RESIDENTS, t("results.all_residents")],
  ]);

  // The edge-effect test of a run of the current situation (OQ-28 decision 3; #198).
  const edgeTest = run.diagnostics?.edge_effect_test as
    | {
        sufficient: boolean;
        limit_min: number;
        smaller_limit_min: number;
        services_not_sufficient: string[];
      }
    | undefined;

  const groupName =
    selection?.group === ALL_RESIDENTS
      ? t("results.all_residents")
      : catalog?.groups.find((g) => g.group_id === selection?.group)?.name;
  const serviceName = catalog?.services.find((s) => s.service_id === selection?.service)?.name;
  // The selected unit's nearest facility in words, with and without the scenario (#254).
  const routeSentence = (): string | null => {
    const r = routes?.get(selectedUnit);
    if (!r || !mode) return null;
    const words = {
      unit: names[selectedUnit] ?? selectedUnit,
      service: serviceName ?? selection?.service ?? "",
      mode: label(t, "mode", mode),
    };
    return run.is_baseline
      ? t("route.single", { ...words, place: place(r.scenario) })
      : t("route.run", {
          ...words,
          after: place(r.scenario),
          before: place(r.baseline, r.scenario),
        });
  };

  const lens = selection
    ? `${label(t, "indicator", selection.indicator)} · ${groupName ?? selection.group} · ${serviceName ?? selection.service}`
    : "";
  const selectedRow = visible.find((r) => r.unit_id === selectedUnit);
  const context: MeaningContext = {
    indicator: selection?.indicator ?? "",
    group: selection?.group ?? "",
    groupName: groupName ?? selection?.group ?? "",
    serviceName: serviceName ?? selection?.service ?? "",
    serviceUnit: catalog?.services.find((s) => s.service_id === selection?.service)?.service_unit,
    travels: whoTravels(rows, selection?.service ?? ""),
  };
  // A row's value in words (#267); a scenario run says that it is the value with the scenario.
  const wordsOf = (r: Row): WordsItem | null => {
    const meaning = meaningOf(t, lang, context, r.unit_name, r.median);
    return meaning && { ...(run.is_baseline ? {} : { label: t("results.value") }), meaning };
  };
  // The diagnostic indicators keep their phrase for the change (#162).
  const changeOf = (r: Row): WordsItem => {
    const text = phraseText(
      t,
      lang,
      context.indicator,
      r.difference,
      unitOfMeasure,
      context.serviceName,
    );
    return { label: t("results.value"), meaning: text ? { text, unitNote: null } : null };
  };

  return (
    <section aria-labelledby="run-title">
      <h2 id="run-title">
        {t("run.title", {
          name: platformText(t, run.scenario_name),
          version: run.scenario_version,
        })}
      </h2>
      {run.diagnostic && <DiagnosticBanner />}
      <RunStatus run={run} onCancel={() => void cancel()} cancelling={cancelling} />
      <p className="muted" data-testid="run-model">
        {t("run.model_line", { model: run.model_id, version: run.model_version })}
      </p>
      <WeightFormNote form={run.w_form} />
      <PublicTransportNote run={run} />
      <WalkingSlopeNote diagnostics={run.diagnostics} />
      <ReusedNote version={run.scenario_version} />
      <ErrorMessage error={error} />
      {run.code_version_dirty && (
        <p className="banner banner--warning" role="note" data-testid="dirty-code">
          {t("run.dirty_code", { code: run.code_version })}
        </p>
      )}
      {run.reuse_refused && (
        <p className="banner banner--warning" role="note" data-testid="reuse-refused">
          {t("run.reuse_refused")} <span className="muted">{serverText(t, run.reuse_refused)}</span>
        </p>
      )}
      {run.samples_estimate_bytes != null &&
        run.samples_limit_bytes != null &&
        run.samples_estimate_bytes > run.samples_limit_bytes && (
          <p className="banner banner--warning" role="note" data-testid="samples-warning">
            {t("run.samples_warning", {
              size: num(run.samples_estimate_bytes / 1e6, lang),
              limit: num(run.samples_limit_bytes / 1e6, lang),
            })}
          </p>
        )}
      {run.buffer_warning && (
        <p className="banner banner--warning" role="note" data-testid="buffer-warning">
          {run.buffer_warning.t0_max_min == null
            ? t("run.buffer_warning_unbounded", { limit: num(run.buffer_warning.limit_min, lang) })
            : t("run.buffer_warning", {
                t0: num(run.buffer_warning.t0_max_min, lang),
                limit: num(run.buffer_warning.limit_min, lang),
              })}
        </p>
      )}
      {edgeTest && (
        // Is the buffer enough? The current situation again with 3/4 of its limit (OQ-28).
        <p
          className={edgeTest.sufficient ? "muted" : "banner banner--warning"}
          role="note"
          data-testid="edge-effect-test"
        >
          {edgeTest.sufficient
            ? t("run.edge_test_sufficient", {
                limit: num(edgeTest.limit_min, lang),
                smaller: num(edgeTest.smaller_limit_min, lang),
              })
            : t("run.edge_test_not_sufficient", {
                limit: num(edgeTest.limit_min, lang),
                smaller: num(edgeTest.smaller_limit_min, lang),
                services: edgeTest.services_not_sufficient.map((id) => names[id] ?? id).join(", "),
              })}
        </p>
      )}
      {dv && dv.id !== run.data_version_id && (
        <p className="banner banner--warning" role="note">
          {t("run.old_data", { run: run.package_version, active: dv.version })}{" "}
          {!run.is_baseline && canEdit(user) && (
            <button type="button" onClick={() => void rerun()}>
              {t("run.rerun_on", { version: dv.version })}
            </button>
          )}
        </p>
      )}

      {succeeded && catalog && selection && (
        <>
          <p className="actions">
            <Link className="button" to={`/runs/${run.id}/compare`}>
              {t("run.compare_baseline")}
            </Link>
            {run.indicators.some((i) => i.id.startsWith("accessibility_")) && (
              <Link className="button" to={`/runs/${run.id}/accessibility`}>
                {t("access.open")}
              </Link>
            )}
            <a className="button" href={exportUrl(run.id, "csv")} download>
              {t("run.export_csv")}
            </a>
            <a className="button" href={exportUrl(run.id, "gpkg")} download>
              {t("run.export_gpkg")}
            </a>
            {run.w_form === "gaussian" && canEdit(user) && (
              <button
                type="button"
                onClick={() => void runCutoff()}
                title={t("run.run_cutoff_title")}
              >
                {t("run.run_cutoff")}
              </button>
            )}
          </p>
          <SamplesPanel run={run} onChange={setRun} />
          <ResultSelectors
            catalog={catalog}
            indicators={run.indicators}
            value={selection}
            onChange={setSelection}
            allResidents={run.all_residents}
            disabledGroups={disabledGroups}
          />
          {run.all_residents && <p className="muted">{t("results.groups_note")}</p>}
          {carDefaults && (
            <p className="banner banner--warning" role="note" data-testid="car-time-defaults">
              {t("results.car_time_defaults", { what: carDefaults })}
            </p>
          )}
          {disabledGroups.has(selection.group) && (
            <p className="banner banner--warning" role="note" data-testid="group-not-computed">
              {t("results.group_disabled", {
                group: groupName ?? selection.group,
                reason: disabledGroups.get(selection.group) ?? "",
              })}
            </p>
          )}
          {run.edge_effect_units.length > 0 && (
            <p className="banner banner--warning" role="note">
              {t("results.edge_effect_units", {
                units: run.edge_effect_units.map((u) => names[u] ?? u).join(", "),
              })}
            </p>
          )}
          <MapOptions value={options} onChange={setOptions} />
          <ResultMaps
            mapLabel={t("run.map_label")}
            rows={visible}
            allRows={rows}
            indicators={run.indicators}
            selection={selection}
            serviceName={serviceName ?? selection.service}
            indicator={indicator}
            unitOfMeasure={unitOfMeasure}
            interval={interval}
            scale={scale}
            places={{ units, facilities, edges, nodes }}
            closed={closed}
            options={options}
            selectedUnit={selectedUnit}
            onSelect={selectOnMap}
            route={mode ? (routes?.get(selectedUnit)?.scenario ?? null) : undefined}
          />
          <p className="muted">{t("legend.central_value_note", { interval })}</p>
          <SelectedUnit
            unitName={selectedRow?.unit_name ?? null}
            lens={lens}
            values={
              selectedRow
                ? [
                    {
                      label: t(run.is_baseline ? "selected.value_current" : "results.value"),
                      value: selectedRow.median,
                      low: selectedRow.low,
                      high: selectedRow.high,
                      interval,
                    },
                    ...(run.is_baseline || selectedRow.baseline == null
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
              !run.is_baseline && selectedRow && selectedRow.difference != null
                ? {
                    label: t("results.changed"),
                    text: changeText(t, lang, selectedRow, unitOfMeasure, indicator?.better),
                  }
                : null
            }
          >
            {selectedRow && <ResultWords items={[wordsOf(selectedRow) ?? changeOf(selectedRow)]} />}
          </SelectedUnit>
          {mode && (
            <UnitRoutePanel
              units={visible.map((r) => ({ id: r.unit_id, name: r.unit_name }))}
              value={selectedUnit}
              onChange={setUnit}
              serviceName={serviceName ?? selection.service}
              mode={mode}
              sentence={routeSentence()}
              note={t("route.run_note")}
            />
          )}
          {paper1 && (
            <UnitDetails
              runId={run.id}
              rows={rows}
              units={visible.map((r) => ({ id: r.unit_id, name: r.unit_name }))}
              unit={selectedUnit}
              onChange={setUnit}
              group={selection.group}
              service={selection.service}
              indicators={run.indicators}
              serviceUnit={
                catalog.services.find((s) => s.service_id === selection.service)?.service_unit
              }
              groupName={groupName ?? selection.group}
              serviceName={serviceName ?? selection.service}
              withScenario={!run.is_baseline}
            />
          )}
          {!options.quality && lowQuality > 0 && (
            <p className="muted" data-testid="quality-hidden">
              {t("results.quality_hidden", { count: lowQuality })}
            </p>
          )}
          {!run.is_baseline && (
            <ResultsSummary
              runId={run.id}
              selection={selection}
              unitType={run.unit_type}
              unit={unitOfMeasure}
              better={indicator?.better}
              serviceName={serviceName ?? selection.service}
            />
          )}
          {paper1 && !run.is_baseline && (
            <ChangeCauses
              runId={run.id}
              group={selection.group}
              service={selection.service}
              units={visible.map((r) => ({ id: r.unit_id, name: r.unit_name }))}
              serviceUnit={
                catalog.services.find((s) => s.service_id === selection.service)?.service_unit
              }
              serviceName={serviceName ?? selection.service}
            />
          )}
          {paper1 ? (
            <WhatIfGuide
              runId={run.id}
              group={selection.group}
              service={selection.service}
              groupName={groupName ?? selection.group}
              serviceName={serviceName ?? selection.service}
              baseline={run.is_baseline}
            />
          ) : (
            run.diagnostic && (
              <p className="muted" data-testid="no-explanation">
                {t("why.diagnostic")}
              </p>
            )
          )}
          {indicator?.deterministic && (
            <p className="muted" data-testid="exact-note">
              {t("results.exact_note")}
            </p>
          )}
          {!run.is_baseline && <DifferenceNote rows={visible} />}
          <p className="muted">{t("selected.table_hint")}</p>
          <ResultsTable
            rows={visible}
            selection={selection}
            groupName={groupName ?? selection.group}
            serviceName={serviceName ?? selection.service}
            unitType={run.unit_type}
            unit={unitOfMeasure}
            interval={interval}
            better={indicator?.better}
            quality={quality}
            scale={scale}
            closed={closed}
            withScenario={!run.is_baseline}
            wordsOf={wordsOf}
            tableRef={tableRef}
            rowProps={rowProps}
          />
          {indicator && !indicator.group_dependent && (
            <p className="muted">{t("results.group_independent")}</p>
          )}
          <MunicipalityTotals
            run={run}
            context={{ ...context, service: selection.service }}
            interval={interval}
            unitNames={names}
          />
          {handCheck && (
            <p data-testid="hand-check">
              {t("run.hand_check", {
                passed: handCheck.baseline.passed,
                checked: handCheck.baseline.checked,
              })}{" "}
              {handCheck.scenario.available
                ? checkedModes.length > 0
                  ? t("run.hand_check_scenario_modes", {
                      passed: handCheck.scenario.passed,
                      checked: handCheck.scenario.checked,
                      modes: checkedModes.join(", "),
                    })
                  : t("run.hand_check_scenario", {
                      passed: handCheck.scenario.passed,
                      checked: handCheck.scenario.checked,
                    })
                : t("run.hand_check_none")}
              {handCheck.scenario.available && uncheckedModes.length > 0 && (
                <>
                  {" "}
                  <span data-testid="hand-check-unchecked">
                    {t("run.hand_check_unchecked", { modes: uncheckedModes.join(", ") })}
                  </span>
                </>
              )}
            </p>
          )}
          {applied.length > 0 && (
            <>
              <h3>{t("run.applied_title")}</h3>
              <ul data-testid="applied-changes">
                {applied.map((line) => (
                  <li key={line}>{serverText(t, line)}</li>
                ))}
              </ul>
            </>
          )}
          {run.travel_times_run_id && (
            <section aria-labelledby="travel-times-title" data-testid="travel-times">
              <h3 id="travel-times-title">{t("run.travel_times_title")}</h3>
              <p>{t("run.travel_times_text")}</p>
              <p>
                <Link to={`/runs/${run.travel_times_run_id}`}>{t("run.travel_times_link")}</Link>
              </p>
            </section>
          )}
          {recordedOnly.length > 0 && (
            <>
              <h3>{t("run.recorded_only_title")}</h3>
              <ul data-testid="recorded-only">
                {recordedOnly.map((line) => (
                  <li key={line}>{serverText(t, line)}</li>
                ))}
              </ul>
            </>
          )}
          <h3>{t("run.changes_title", { unit: label(t, "unit_type", run.unit_type) })}</h3>
          {changedUnits.length === 0 ? (
            <p data-testid="no-changes">{t("run.no_changes")}</p>
          ) : (
            <ul data-testid="unit-changes">
              {changedUnits.map((c) => (
                <li key={String(c.unit_id)}>
                  <strong>{names[String(c.unit_id)] ?? String(c.unit_id)}</strong>{" "}
                  <span className="muted">{t("results.code", { code: String(c.unit_id) })}</span>
                  <ul>
                    {(c.details as string[]).map((d) => (
                      <li key={d}>{serverText(t, d, names)}</li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </>
      )}

      {siblings.length > 1 && (
        <>
          <h3>{t("run.siblings")}</h3>
          <ul data-testid="sibling-runs">
            {siblings
              .filter((s) => s.id !== run.id)
              .map((s) => (
                <li key={s.id}>
                  <Link to={`/runs/${s.id}`}>
                    {t("run.sibling", {
                      version: s.scenario_version,
                      data: s.package_version,
                      status: label(t, "status", s.status),
                      created: formatDateTime(lang, s.created_at),
                    })}
                    {s.w_form === "cutoff" && `, ${label(t, "weight_form", s.w_form)}`}
                  </Link>{" "}
                  {succeeded && s.status === "succeeded" && (
                    <Link to={`/runs/${run.id}/compare?with=${s.id}`}>{t("run.compare_with")}</Link>
                  )}
                </li>
              ))}
          </ul>
        </>
      )}
      <h3>{t("run.reproducibility")}</h3>
      <dl className="repro">
        {(
          [
            [
              "scenario",
              `${platformText(t, run.scenario_name)} (v${String(run.scenario_version)})`,
            ],
            ["data", `${run.package_id} ${run.package_version}`],
            ["code", run.code_version],
            ["model", `${run.model_id} ${run.model_version}`],
            // The form of the access weight (Spec 01 R10, #81), for a model that has one.
            ...(run.w_form
              ? ([["weight_form", label(t, "weight_form", run.w_form)]] as const)
              : []),
            // Paper 1 runs: the parameter set they drew from and the period (ADR 0021, R32).
            ...(run.parameter_set_version
              ? ([
                  [
                    "parameter_set",
                    `${run.parameter_set_version} (SHA-256 ${run.parameter_set_sha256 ?? "—"})`,
                  ],
                  ["period", `${run.reference_period ?? ""} (${t("run.period_week")})`],
                ] as const)
              : []),
            [
              "seed",
              run.seed_source === "drawn"
                ? t("run.seed_drawn", { seed: run.seed })
                : String(run.seed),
            ],
            ["config", JSON.stringify(run.config)],
            ["hash", run.input_hash],
            ["samples", run.samples_sha256 ?? "—"],
            // The draws of every input (R26, #75), for the runs that store them.
            ...(run.inputs_sha256 ? ([["inputs", run.inputs_sha256]] as const) : []),
            [
              "environment",
              run.environment
                ? Object.entries(run.environment)
                    .map(([k, v]) => `${k} ${v}`)
                    .join(" · ")
                : "—",
            ],
            [
              "created",
              `${formatDateTime(lang, run.created_at)} (${run.created_by ?? t("scenarios.system")})`,
            ],
            ["finished", formatDateTime(lang, run.finished_at)],
          ] as const
        ).map(([k, v]) => (
          <div className="dl-row" key={k}>
            <dt>{label(t, "repro", k)}</dt>
            <dd>
              <code>{v}</code>
            </dd>
          </div>
        ))}
      </dl>
      <p>
        <Link to={`/scenarios/${run.scenario_id}`}>{t("run.open_scenario")}</Link>
      </p>
    </section>
  );
}

/** The sentence above the results table (#162), from the backend summary of changes. */
function ResultsSummary({
  runId,
  selection,
  unitType,
  unit,
  better,
  serviceName,
}: {
  runId: string;
  selection: Selection;
  unitType: string;
  unit: string;
  better: "lower" | "higher" | null | undefined;
  serviceName: string;
}) {
  const { t, lang } = useT();
  const [summary, setSummary] = useState<Schemas["ResultSummaryOut"] | null>(null);
  const { group, service, indicator } = selection;
  useEffect(() => {
    unwrap(
      api.GET("/runs/{run_id}/summary", {
        params: { path: { run_id: runId }, query: { group, service, indicator } },
      }),
    )
      .then(setSummary)
      // The sentence only adds to the table below it: without it the page still says everything.
      .catch(() => {
        setSummary(null);
      });
  }, [runId, group, service, indicator]);
  if (!summary) return null;
  return (
    <p data-testid="results-summary">
      {summaryText(t, lang, summary, unitType, unit, better, serviceName)}
    </p>
  );
}

function summaryText(
  t: Translate,
  lang: string,
  sum: Schemas["ResultSummaryOut"],
  unitType: string,
  unit: string,
  better: "lower" | "higher" | null | undefined,
  service: string,
): string {
  const unitPlural = label(t, "unit_type", `${unitType}_plural`);
  const indicatorName = label(t, "indicator", sum.indicator);
  // Without a value to compare with, nothing can be said about change (#356).
  if (sum.without_baseline === sum.units) {
    return t("results.summary_no_baseline", { indicator: indicatorName });
  }
  const without =
    sum.without_baseline > 0
      ? [t("results.summary_without_baseline", { count: sum.without_baseline })]
      : [];
  if (sum.changed.length === 0) {
    const none = t("results.summary_none", {
      indicator: indicatorName,
      units: sum.unchanged,
      unit_plural: unitPlural,
    });
    return [none, ...without].join(" ");
  }
  const shown = sum.changed.slice(0, 3).map((c) =>
    t("results.summary_item", {
      name: c.unit_name,
      before: intervalText(t, lang, c.before, c.before_low, c.before_high, unit),
      after: intervalText(t, lang, c.after, c.after_low, c.after_high, unit),
      phrase:
        // A range has no place in the phrase: with one, the difference itself is given (#43).
        (c.difference_kind === "draws"
          ? null
          : phraseText(t, lang, sum.indicator, c.difference, unit, service)) ??
        changeText(t, lang, { ...c, changed: true }, unit, better),
    }),
  );
  if (sum.changed.length > 3) {
    shown.push(t("results.summary_more", { count: sum.changed.length - 3 }));
  }
  const parts = [
    t("results.summary_changed", {
      indicator: indicatorName,
      changed: sum.changed.length,
      units: sum.units,
      unit_plural: unitPlural,
      list: shown.join("; "),
    }),
  ];
  if (sum.unchanged > 0) parts.push(t("results.summary_unchanged", { unchanged: sum.unchanged }));
  return [...parts, ...without].join(" ");
}
