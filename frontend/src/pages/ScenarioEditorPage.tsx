import type { Feature, FeatureCollection } from "geojson";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { api, getCatalog, getLayer, unwrap, type Schemas } from "../api/client";
import { canEdit, useSession } from "../app/session";
import { ErrorMessage } from "../components/ErrorMessage";
import { LatestRun } from "../components/LatestRun";
import { label } from "../components/labels";
import { PreviewPanel } from "../components/PreviewPanel";
import { reuseState } from "../components/reuse";
import { useScenarioPreview } from "../components/useScenarioPreview";
import { useT } from "../i18n/context";
import { platformText, serverText } from "../i18n/server";
import { MapView, type MapLayer } from "../map/MapView";
import { edgeStyle, facilityPoint } from "../map/styles";

type Body = Schemas["ScenarioBody"];
type Severity = Schemas["SeverityIn"];
type CapacityChange = Schemas["CapacityChangeIn"];
type NewFacility = Schemas["NewFacilityIn"];
type EdgeChange = Schemas["EdgeChangeIn"];

/** A scenario D change (OQ-44): a relative travel-time increase on one road for one mode. */
function isSlower(c: EdgeChange): boolean {
  return c.quantity === "travel_time" && c.change === "relative" && c.amount > 0;
}

/** Scenario D changes grouped by mode and percent, for one line each (#199). */
function slowerGroups(changes: EdgeChange[]): { mode: Mode; amount: number; edges: string[] }[] {
  const groups = new Map<string, { mode: Mode; amount: number; edges: string[] }>();
  for (const c of changes.filter(isSlower)) {
    const key = `${c.mode}|${String(c.amount)}`;
    const group = groups.get(key) ?? { mode: c.mode, amount: c.amount, edges: [] };
    group.edges.push(c.edge_id);
    groups.set(key, group);
  }
  return [...groups.values()]
    .map((g) => ({ ...g, edges: g.edges.sort() }))
    .sort((a, b) => a.mode.localeCompare(b.mode) || a.amount - b.amount);
}
type Mode = "walk" | "car" | "public_transport";
type ClosedDirection = "inDirection" | "inOppositeDirection";

interface Draft {
  name: string;
  description: string;
  visibility: "private" | "shared";
  body: Required<Body>;
}

const EMPTY: Draft = {
  name: "",
  description: "",
  visibility: "private",
  body: {
    schema_version: "1.0",
    capacity_changes: [],
    new_facilities: [],
    network_changes: { edge_changes: [], new_edges: [] },
    population_changes: [],
    severities: [],
    closed_edges: null,
    rationing: null,
    reference_level: null,
  },
};

function normalise(body: Body): Required<Body> {
  return {
    schema_version: "1.0",
    capacity_changes: body.capacity_changes ?? [],
    new_facilities: body.new_facilities ?? [],
    // Placeholders without an editor yet (ADR 0016): kept as they are, so saving never drops them.
    network_changes: body.network_changes ?? { edge_changes: [], new_edges: [] },
    population_changes: body.population_changes ?? [],
    severities: body.severities ?? [],
    closed_edges: body.closed_edges ?? null,
    rationing: body.rationing ?? null,
    reference_level: body.reference_level ?? null,
  };
}

function fid(f: Feature): string {
  return String(f.id ?? "");
}

export function ScenarioEditorPage() {
  const { t } = useT();
  const { scenarioId } = useParams();
  const navigate = useNavigate();
  const { activeDataVersion: dv, config, user } = useSession();
  const [scenario, setScenario] = useState<Schemas["ScenarioOut"] | null>(null);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [dirty, setDirty] = useState(false);
  const [facilities, setFacilities] = useState<FeatureCollection | null>(null);
  const [edges, setEdges] = useState<FeatureCollection | null>(null);
  const [nodes, setNodes] = useState<FeatureCollection | null>(null);
  const [services, setServices] = useState<Schemas["ServiceOut"][]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [validation, setValidation] = useState<Schemas["ValidationOut"] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [seed, setSeed] = useState(1);
  const [delay, setDelay] = useState("");
  // Saving or starting a run: the buttons wait, so a double click never saves or runs twice.
  const [busy, setBusy] = useState(false);

  // The settings of a run, and of a preview, started from this screen.
  const runConfig: Schemas["RunConfigIn"] = delay === "" ? {} : { step_delay_s: Number(delay) };
  const preview = useScenarioPreview(draft.body, seed, runConfig);

  const editable = scenario ? scenario.can_edit : canEdit(user);

  useEffect(() => {
    if (!scenarioId) return;
    unwrap(api.GET("/scenarios/{scenario_id}", { params: { path: { scenario_id: scenarioId } } }))
      .then((s) => {
        setScenario(s);
        setDraft({
          name: s.current.name,
          description: s.current.description,
          visibility: s.visibility,
          body: normalise(s.current.body),
        });
        setDirty(false);
      })
      .catch(setError);
  }, [scenarioId]);

  useEffect(() => {
    if (!dv) return;
    Promise.all([
      getLayer(dv.id, "facilities"),
      getLayer(dv.id, "network_edges"),
      getLayer(dv.id, "network_nodes"),
      getCatalog(dv.id),
    ])
      .then(([f, e, n, c]) => {
        setFacilities(f);
        setEdges(e);
        setNodes(n);
        setServices(c.services);
      })
      .catch(setError);
  }, [dv]);

  // Live validation (debounced): schema and references against the active data version.
  const latest = useRef(0);
  useEffect(() => {
    const id = ++latest.current;
    const timer = window.setTimeout(() => {
      unwrap(api.POST("/scenarios/validate", { body: draft as unknown as Record<string, never> }))
        .then((v) => {
          if (id === latest.current) setValidation(v);
        })
        .catch(setError);
    }, 300);
    return () => {
      window.clearTimeout(timer);
    };
  }, [draft]);

  function update(change: (d: Draft) => Draft) {
    setDraft((d) => change(d));
    setDirty(true);
    setMessage(null);
  }
  function updateBody(change: (b: Required<Body>) => Required<Body>) {
    update((d) => ({ ...d, body: change(d.body) }));
  }

  const closed = new Set(draft.body.closed_edges?.edge_ids ?? []);
  const affected = new Set([
    ...draft.body.severities.map((s) => s.facility_id),
    ...draft.body.capacity_changes.map((c) => c.facility_id),
  ]);

  function toggleEdge(edgeId: string) {
    updateBody((b) => {
      const ids = new Set(b.closed_edges?.edge_ids ?? []);
      if (ids.has(edgeId)) ids.delete(edgeId);
      else ids.add(edgeId);
      const modes: Mode[] = b.closed_edges?.modes ?? ["walk", "car"];
      const directions = Object.fromEntries(
        Object.entries(b.closed_edges?.directions ?? {}).filter(([id]) => ids.has(id)),
      );
      return {
        ...b,
        closed_edges: ids.size ? { edge_ids: [...ids].sort(), modes, directions } : null,
      };
    });
  }

  /** Close an edge in both directions (""), or one way only (ADR 0024, INSPIRE values). */
  function setDirection(edgeId: string, direction: "" | ClosedDirection) {
    updateBody((b) => {
      if (!b.closed_edges) return b;
      const directions = Object.fromEntries(
        Object.entries(b.closed_edges.directions ?? {}).filter(([id]) => id !== edgeId),
      );
      if (direction) directions[edgeId] = direction;
      return { ...b, closed_edges: { ...b.closed_edges, directions } };
    });
  }

  const mapLayers = useMemo<MapLayer[]>(() => {
    const out: MapLayer[] = [];
    if (edges) {
      out.push({
        id: "edges",
        data: edges,
        style: (f) => edgeStyle(f, closed.has(fid(f))),
        tooltip: (f) => `${fid(f)}${closed.has(fid(f)) ? ` (${t("editor.closed")})` : ""}`,
        ...(editable
          ? {
              onSelect: (f: Feature) => {
                if ((f.properties as { closable?: boolean } | null)?.closable) toggleEdge(fid(f));
              },
            }
          : {}),
      });
    }
    if (facilities) {
      out.push({
        id: "facilities",
        data: facilities,
        point: (f) => facilityPoint(f, affected.has(fid(f)) || selected === fid(f)),
        tooltip: fid,
        onSelect: (f) => {
          setSelected(fid(f));
        },
      });
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- closed/affected derive from draft
  }, [edges, facilities, draft, selected, editable, t]);

  /** Save the draft (a new scenario or a new version); null when saving failed. */
  async function save(): Promise<Schemas["ScenarioOut"] | null> {
    setError(null);
    try {
      const body = draft as unknown as Schemas["ScenarioIn"];
      const saved = scenario
        ? await unwrap(
            api.PUT("/scenarios/{scenario_id}", {
              params: { path: { scenario_id: scenario.id } },
              body,
            }),
          )
        : await unwrap(api.POST("/scenarios", { body }));
      setScenario(saved);
      setDirty(false);
      setMessage(t("editor.saved", { version: saved.latest_version }));
      if (!scenario) void navigate(`/scenarios/${saved.id}`, { replace: true });
      return saved;
    } catch (e) {
      setError(e);
      return null;
    }
  }

  /** Run the latest saved version; an identical finished run opens instead (ADR 0017). */
  async function run(id: string) {
    setError(null);
    try {
      const created = await unwrap(
        api.POST("/runs", {
          body: {
            scenario_id: id,
            seed,
            force: false,
            config: runConfig,
          },
        }),
      );
      void navigate(`/runs/${created.id}`, { state: reuseState(created) });
    } catch (e) {
      setError(e);
    }
  }

  /** Save, then run what was saved (#187); when saving fails, nothing runs. */
  async function saveAndRun() {
    const saved = await save();
    if (saved) await run(saved.id);
  }

  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    try {
      await action();
    } finally {
      setBusy(false);
    }
  }

  const selectedFeature = facilities?.features.find((f) => fid(f) === selected);
  const selectedServices = Object.keys(
    (selectedFeature?.properties as { services?: Record<string, unknown> } | null)?.services ?? {},
  );
  const severity = draft.body.severities.find((s) => s.facility_id === selected);
  const valid = validation?.valid === true;
  // A preview needs only valid changes: a scenario without a name yet can have one (#157).
  const validChanges =
    validation !== null &&
    validation.problems.length === 0 &&
    validation.errors.every((e) => e.loc[0] !== "body");

  return (
    <section aria-labelledby="editor-title">
      <h2 id="editor-title">
        {scenario
          ? t("editor.title_edit", { name: platformText(t, scenario.name) })
          : t("editor.title_new")}
      </h2>
      {scenario && (
        <p className="muted">
          {t("editor.version_info", {
            version: scenario.latest_version,
            data: scenario.current.data_version.version,
            owner: scenario.owner ?? t("scenarios.system"),
          })}{" "}
          <Link to="/scenarios">{t("editor.back")}</Link>
        </p>
      )}
      {scenario && (
        <p data-testid="scenario-latest-run">
          {t("scenarios.latest_run")}: <LatestRun item={scenario} user={user} />
        </p>
      )}
      {!editable && <p role="note">{t("editor.read_only")}</p>}
      {scenario && scenario.problems.length > 0 && (
        <div className="banner banner--warning" role="note">
          <p>{t("editor.revalidation", { data: dv?.version ?? "" })}</p>
          <ul>
            {scenario.problems.map((p) => (
              <li key={p}>{serverText(t, p)}</li>
            ))}
          </ul>
        </div>
      )}
      <fieldset disabled={!editable}>
        <legend>{t("editor.general")}</legend>
        <label>
          {t("editor.name")}
          <input
            name="name"
            value={editable ? draft.name : platformText(t, draft.name)}
            onChange={(e) => {
              update((d) => ({ ...d, name: e.target.value }));
            }}
          />
        </label>
        <label>
          {t("editor.description")}
          <textarea
            name="description"
            value={editable ? draft.description : platformText(t, draft.description)}
            onChange={(e) => {
              update((d) => ({ ...d, description: e.target.value }));
            }}
          />
        </label>
        <label>
          {t("editor.visibility")}
          <select
            value={draft.visibility}
            onChange={(e) => {
              update((d) => ({ ...d, visibility: e.target.value as Draft["visibility"] }));
            }}
          >
            <option value="private">{label(t, "visibility", "private")}</option>
            <option value="shared">{label(t, "visibility", "shared")}</option>
          </select>
        </label>
        <p className="muted" data-testid="visibility-hint">
          {draft.visibility === "private"
            ? t("editor.visibility_private_hint")
            : t("editor.visibility_shared_hint")}
        </p>
        <label>
          {t("editor.rationing")}
          <select
            value={draft.body.rationing ?? ""}
            onChange={(e) => {
              const v = e.target.value;
              updateBody((b) => ({ ...b, rationing: v === "" ? null : (v as "uniform") }));
            }}
          >
            <option value="">{t("editor.none")}</option>
            <option value="uniform">{label(t, "rationing", "uniform")}</option>
            <option value="concentrated">{label(t, "rationing", "concentrated")}</option>
          </select>
        </label>
        <label>
          {t("editor.reference_level")}
          <select
            value={draft.body.reference_level ?? ""}
            onChange={(e) => {
              const v = e.target.value;
              updateBody((b) => ({ ...b, reference_level: v === "" ? null : (v as "minor") }));
            }}
          >
            <option value="">{t("editor.not_reference")}</option>
            <option value="minor">{label(t, "reference", "minor")}</option>
            <option value="moderate">{label(t, "reference", "moderate")}</option>
            <option value="severe">{label(t, "reference", "severe")}</option>
          </select>
        </label>
        <p className="muted">{t("editor.oq_note")}</p>
      </fieldset>

      <div className="map-grid">
        <MapView
          label={t("editor.map_label")}
          layers={mapLayers}
          basemap={config?.basemap ?? "blank"}
        />
        <aside className="panel" aria-live="polite">
          <h3>{t("editor.selected_facility")}</h3>
          {!selected && <p>{t("editor.select_facility_hint")}</p>}
          {selected && (
            <fieldset disabled={!editable}>
              <legend>{selected}</legend>
              <label>
                {t("editor.severity")}
                <input
                  type="number"
                  name="severity"
                  min={0}
                  max={1}
                  step={0.25}
                  value={severity?.severity ?? ""}
                  onChange={(e) => {
                    const raw = e.target.value;
                    updateBody((b) => {
                      const rest = b.severities.filter((s) => s.facility_id !== selected);
                      const next: Severity[] =
                        raw === ""
                          ? rest
                          : [...rest, { facility_id: selected, severity: Number(raw) }];
                      return { ...b, severities: next };
                    });
                  }}
                />
              </label>
              <p className="muted">{t("editor.severity_help")}</p>
              <CapacityForm
                key={selected}
                facility={selected}
                services={selectedServices}
                onAdd={(c) => {
                  updateBody((b) => ({ ...b, capacity_changes: [...b.capacity_changes, c] }));
                }}
              />
            </fieldset>
          )}
        </aside>
      </div>

      <h3>{t("editor.changes")}</h3>
      <ChangeList
        draft={draft}
        editable={editable}
        onRemoveSeverity={(id) => {
          updateBody((b) => ({
            ...b,
            severities: b.severities.filter((s) => s.facility_id !== id),
          }));
        }}
        onRemoveCapacity={(i) => {
          updateBody((b) => ({
            ...b,
            capacity_changes: b.capacity_changes.filter((_, j) => j !== i),
          }));
        }}
        onRemoveNew={(i) => {
          updateBody((b) => ({ ...b, new_facilities: b.new_facilities.filter((_, j) => j !== i) }));
        }}
        onRemoveSlower={(mode, amount) => {
          updateBody((b) => ({
            ...b,
            network_changes: {
              ...b.network_changes,
              edge_changes: (b.network_changes.edge_changes ?? []).filter(
                (c) => !(isSlower(c) && c.mode === mode && c.amount === amount),
              ),
            },
          }));
        }}
        onModes={(modes) => {
          updateBody((b) => ({
            ...b,
            closed_edges: b.closed_edges ? { ...b.closed_edges, modes } : null,
          }));
        }}
      />

      <details>
        <summary>{t("editor.facilities_and_edges")}</summary>
        <h4>{t("layer.facilities")}</h4>
        <ul className="feature-list">
          {facilities?.features.map((f) => (
            <li key={fid(f)}>
              <button
                type="button"
                onClick={() => {
                  setSelected(fid(f));
                }}
              >
                {t("editor.select", { id: fid(f) })}
              </button>
            </li>
          ))}
        </ul>
        <h4>{t("layer.network_edges")}</h4>
        <ul className="feature-list">
          {edges?.features.map((f) => {
            const props = f.properties as {
              closable?: boolean;
              from_node_id?: string;
              to_node_id?: string;
            } | null;
            const closable = props?.closable === true;
            const from = props?.from_node_id ?? "";
            const to = props?.to_node_id ?? "";
            return (
              <li key={fid(f)}>
                <button
                  type="button"
                  disabled={!editable || !closable}
                  onClick={() => {
                    toggleEdge(fid(f));
                  }}
                >
                  {closed.has(fid(f))
                    ? t("editor.reopen_edge", { id: fid(f) })
                    : t("editor.close_edge", { id: fid(f) })}
                </button>
                {!closable && <span className="muted"> {t("editor.not_closable")}</span>}
                {closed.has(fid(f)) && (
                  <label>
                    {t("editor.closed_direction")}{" "}
                    <select
                      disabled={!editable}
                      value={draft.body.closed_edges?.directions?.[fid(f)] ?? ""}
                      onChange={(e) => {
                        setDirection(fid(f), e.target.value as "" | ClosedDirection);
                      }}
                    >
                      <option value="">{t("editor.direction_both")}</option>
                      <option value="inDirection">
                        {t("editor.direction_one_way", { start: from, end: to })}
                      </option>
                      <option value="inOppositeDirection">
                        {t("editor.direction_one_way", { start: to, end: from })}
                      </option>
                    </select>
                  </label>
                )}
              </li>
            );
          })}
        </ul>
      </details>

      {editable && edges && (
        <SlowerRoadsForm
          edges={edges.features.map(fid)}
          onAdd={(mode, amount, ids) => {
            updateBody((b) => {
              const keep = (b.network_changes.edge_changes ?? []).filter(
                (c) =>
                  !(ids.includes(c.edge_id) && c.mode === mode && c.quantity === "travel_time"),
              );
              const added: EdgeChange[] = ids.map((edge_id) => ({
                edge_id,
                mode,
                quantity: "travel_time",
                change: "relative",
                amount,
              }));
              return {
                ...b,
                network_changes: { ...b.network_changes, edge_changes: [...keep, ...added] },
              };
            });
          }}
        />
      )}

      {editable && nodes && (
        <NewFacilityForm
          nodes={nodes.features.map(fid)}
          services={services.map((s) => s.service_id)}
          onAdd={(n) => {
            updateBody((b) => ({ ...b, new_facilities: [...b.new_facilities, n] }));
          }}
        />
      )}

      <section aria-live="polite" aria-labelledby="validation-title" className="panel">
        <h3 id="validation-title">{t("editor.validation")}</h3>
        {validation === null && <p>{t("editor.validating")}</p>}
        {validation?.valid && <p data-testid="validation-ok">{t("editor.valid")}</p>}
        {validation && !validation.valid && (
          <ul data-testid="validation-errors" className="error">
            {validation.errors.map((e) => (
              <li key={`${e.loc.join(".")}:${e.msg}`}>
                {e.loc.filter((l) => l !== "body").join(" › ")}: {e.msg}
              </li>
            ))}
            {validation.problems.map((p) => (
              <li key={p}>{serverText(t, p)}</li>
            ))}
          </ul>
        )}
      </section>

      <ErrorMessage error={error} />
      {message && <p role="status">{message}</p>}
      {editable && (
        <p className="actions">
          <button type="button" onClick={() => void act(save)} disabled={!valid || !dirty || busy}>
            {scenario ? t("editor.save_version") : t("editor.save")}
          </button>
          <button
            type="button"
            onClick={() => void act(saveAndRun)}
            disabled={!valid || !dirty || busy}
          >
            {t("editor.save_run")}
          </button>
          <button
            type="button"
            onClick={() => void preview.start()}
            disabled={!validChanges || busy || preview.starting}
            title={t("preview.button_title")}
          >
            {t("editor.preview")}
          </button>
          {scenario && (
            <>
              {dv && dv.id !== scenario.current.data_version.id && (
                <span className="note" data-testid="data-differs">
                  {t("editor.data_differs", {
                    created: scenario.current.data_version.version,
                    active: dv.version,
                  })}
                </span>
              )}
              <label>
                {t("editor.seed")}
                <input
                  type="number"
                  min={0}
                  value={seed}
                  onChange={(e) => {
                    setSeed(Number(e.target.value));
                  }}
                />
              </label>
              <label>
                {t("editor.step_delay")}
                <input
                  type="number"
                  min={0}
                  max={60}
                  step={0.5}
                  placeholder={t("editor.step_delay_default")}
                  value={delay}
                  onChange={(e) => {
                    setDelay(e.target.value);
                  }}
                />
              </label>
              <button
                type="button"
                onClick={() => void act(() => run(scenario.id))}
                disabled={dirty || !valid || busy}
              >
                {t("editor.run")}
              </button>
            </>
          )}
        </p>
      )}
      {editable && <PreviewPanel state={preview} />}
    </section>
  );
}

const CAPACITY_INPUTS = ["places", "staff", "staff_hours", "opening_hours", "throughput"] as const;
const SOURCE_LEVELS = ["facility_data", "declared", "regulatory", "expert"] as const;
type SourceLevel = (typeof SOURCE_LEVELS)[number];

/** A capacity input of a new facility with its source level, which the user chooses (#78). */
function InputWithLevel({
  name,
  value,
  level,
  onValue,
  onLevel,
}: {
  name: "places" | "staff_hours" | "opening_hours";
  value: string;
  level: SourceLevel | "";
  onValue: (v: string) => void;
  onLevel: (l: SourceLevel | "") => void;
}) {
  const { t } = useT();
  return (
    <>
      <label>
        {t(`editor.input_${name}`)}
        <input
          type="number"
          min={0}
          max={name === "opening_hours" ? 168 : undefined}
          value={value}
          onChange={(e) => {
            onValue(e.target.value);
          }}
        />
      </label>
      <label>
        {t("editor.source_level", { input: t(`editor.input_${name}`) })}
        <select
          value={level}
          required={value !== ""}
          onChange={(e) => {
            onLevel(e.target.value as SourceLevel | "");
          }}
        >
          <option value="">{t("editor.source_level_choose")}</option>
          {SOURCE_LEVELS.map((l) => (
            <option key={l} value={l}>
              {t(`source.${l}`)}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}

function CapacityForm({
  facility,
  services,
  onAdd,
}: {
  facility: string;
  services: string[];
  onAdd: (c: CapacityChange) => void;
}) {
  const { t } = useT();
  const [service, setService] = useState(services[0] ?? "");
  const [input, setInput] = useState<CapacityChange["capacity_input"]>("staff");
  const [mode, setMode] = useState<CapacityChange["mode"]>("relative");
  const [amount, setAmount] = useState("20");
  return (
    <div className="subform">
      <h4>{t("editor.capacity_change")}</h4>
      <label>
        {t("editor.service")}
        <select
          value={service}
          onChange={(e) => {
            setService(e.target.value);
          }}
        >
          {services.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </label>
      <label>
        {t("editor.capacity_input")}
        <select
          value={input}
          onChange={(e) => {
            setInput(e.target.value as CapacityChange["capacity_input"]);
          }}
        >
          {CAPACITY_INPUTS.map((k) => (
            <option key={k} value={k}>
              {t(`editor.input_${k}`)}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("editor.mode")}
        <select
          value={mode}
          onChange={(e) => {
            setMode(e.target.value as CapacityChange["mode"]);
          }}
        >
          <option value="relative">{t("editor.relative")}</option>
          <option value="absolute">{t("editor.absolute")}</option>
        </select>
      </label>
      <label>
        {t("editor.amount")}
        <input
          type="number"
          value={amount}
          onChange={(e) => {
            setAmount(e.target.value);
          }}
        />
      </label>
      <button
        type="button"
        disabled={!service || amount === ""}
        onClick={() => {
          onAdd({
            facility_id: facility,
            service_id: service,
            capacity_input: input,
            mode,
            amount: Number(amount),
          });
        }}
      >
        {t("editor.add_change")}
      </button>
    </div>
  );
}

/** Scenario D (OQ-44): make the roads the user ticks slower by a percent, for one mode. */
function SlowerRoadsForm({
  edges,
  onAdd,
}: {
  edges: string[];
  onAdd: (mode: Mode, amount: number, ids: string[]) => void;
}) {
  const { t } = useT();
  const [picked, setPicked] = useState<string[]>([]);
  const [mode, setMode] = useState<Mode>("car");
  const [amount, setAmount] = useState("20");
  const value = Number(amount);
  return (
    <details className="subform" data-testid="slower-roads-form">
      <summary>{t("editor.slower_title")}</summary>
      <p className="muted">{t("editor.slower_help")}</p>
      <fieldset className="feature-list">
        <legend>{t("editor.slower_roads")}</legend>
        {edges.map((id) => (
          <label key={id}>
            <input
              type="checkbox"
              checked={picked.includes(id)}
              onChange={(e) => {
                setPicked(e.target.checked ? [...picked, id] : picked.filter((x) => x !== id));
              }}
            />{" "}
            {id}
          </label>
        ))}
      </fieldset>
      <label>
        {t("editor.slower_mode")}
        <select
          value={mode}
          onChange={(e) => {
            setMode(e.target.value as Mode);
          }}
        >
          <option value="car">{label(t, "mode", "car")}</option>
          <option value="walk">{label(t, "mode", "walk")}</option>
        </select>
      </label>
      <label>
        {t("editor.slower_percent")}
        <input
          type="number"
          min={1}
          value={amount}
          onChange={(e) => {
            setAmount(e.target.value);
          }}
        />
      </label>
      <button
        type="button"
        disabled={picked.length === 0 || !(value > 0)}
        onClick={() => {
          onAdd(mode, value, [...picked].sort());
          setPicked([]);
        }}
      >
        {t("editor.slower_add", { count: picked.length })}
      </button>
    </details>
  );
}

function NewFacilityForm({
  nodes,
  services,
  onAdd,
}: {
  nodes: string[];
  services: string[];
  onAdd: (n: NewFacility) => void;
}) {
  const { t } = useT();
  const [id, setId] = useState("F-NEW-1");
  const [name, setName] = useState("");
  const [node, setNode] = useState(nodes[0] ?? "");
  const [picked, setService] = useState("");
  // The catalog may arrive after the form: default to its first service until one is picked.
  const service = picked || (services[0] ?? "");
  const [throughput, setThroughput] = useState("");
  const [places, setPlaces] = useState("");
  const [placesLevel, setPlacesLevel] = useState<SourceLevel | "">("");
  const [staffHours, setStaffHours] = useState("");
  const [staffLevel, setStaffLevel] = useState<SourceLevel | "">("");
  const [openHours, setOpenHours] = useState("");
  const [hoursLevel, setHoursLevel] = useState<SourceLevel | "">("");
  const missingLevel =
    (places !== "" && !placesLevel) ||
    (staffHours !== "" && !staffLevel) ||
    (openHours !== "" && !hoursLevel);
  const num = (v: string) => (v === "" ? null : Number(v));
  return (
    <details className="subform">
      <summary>{t("editor.new_facility")}</summary>
      <label>
        {t("editor.facility_id")}
        <input
          value={id}
          onChange={(e) => {
            setId(e.target.value);
          }}
        />
      </label>
      <label>
        {t("editor.facility_name")}
        <input
          value={name}
          onChange={(e) => {
            setName(e.target.value);
          }}
        />
      </label>
      <label>
        {t("editor.node")}
        <select
          value={node}
          onChange={(e) => {
            setNode(e.target.value);
          }}
        >
          {nodes.map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </label>
      <label>
        {t("editor.service")}
        <select
          value={service}
          onChange={(e) => {
            setService(e.target.value);
          }}
        >
          {services.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </label>
      <p className="muted">{t("editor.new_facility_inputs")}</p>
      <InputWithLevel
        name="places"
        value={places}
        level={placesLevel}
        onValue={setPlaces}
        onLevel={setPlacesLevel}
      />
      <InputWithLevel
        name="staff_hours"
        value={staffHours}
        level={staffLevel}
        onValue={setStaffHours}
        onLevel={setStaffLevel}
      />
      <InputWithLevel
        name="opening_hours"
        value={openHours}
        level={hoursLevel}
        onValue={setOpenHours}
        onLevel={setHoursLevel}
      />
      <label>
        {t("editor.input_throughput")}
        <input
          type="number"
          min={0}
          value={throughput}
          onChange={(e) => {
            setThroughput(e.target.value);
          }}
        />
      </label>
      {missingLevel && <p className="error">{t("editor.source_level_missing")}</p>}
      <button
        type="button"
        disabled={!id || !name || !node || !service || missingLevel}
        onClick={() => {
          onAdd({
            facility_id: id,
            name,
            facility_type: "new",
            node_id: node,
            services: [
              {
                service_id: service,
                throughput: num(throughput),
                places: num(places),
                places_source: placesLevel || null,
                staff_hours_week: num(staffHours),
                staff_source: staffLevel || null,
                opening_hours_week: num(openHours),
                hours_source: hoursLevel || null,
              },
            ],
          });
        }}
      >
        {t("editor.add_facility")}
      </button>
    </details>
  );
}

function ChangeList({
  draft,
  editable,
  onRemoveSeverity,
  onRemoveCapacity,
  onRemoveNew,
  onRemoveSlower,
  onModes,
}: {
  draft: Draft;
  editable: boolean;
  onRemoveSeverity: (id: string) => void;
  onRemoveCapacity: (index: number) => void;
  onRemoveNew: (index: number) => void;
  onRemoveSlower: (mode: Mode, amount: number) => void;
  onModes: (modes: Mode[]) => void;
}) {
  const { t } = useT();
  const b = draft.body;
  const slower = slowerGroups(b.network_changes.edge_changes ?? []);
  const network =
    (b.network_changes.edge_changes ?? []).filter((c) => !isSlower(c)).length +
    (b.network_changes.new_edges?.length ?? 0);
  const placeholders = b.population_changes.length;
  const nothing =
    b.severities.length === 0 &&
    b.capacity_changes.length === 0 &&
    b.new_facilities.length === 0 &&
    placeholders === 0 &&
    network === 0 &&
    slower.length === 0 &&
    !b.closed_edges;
  if (nothing) return <p>{t("editor.no_changes")}</p>;
  const modes = b.closed_edges?.modes ?? [];
  return (
    <ul className="change-list" data-testid="change-list">
      {b.severities.map((s) => (
        <li key={`sev-${s.facility_id}`}>
          {t("editor.change_severity", { id: s.facility_id, value: s.severity })}{" "}
          {editable && (
            <button
              type="button"
              onClick={() => {
                onRemoveSeverity(s.facility_id);
              }}
            >
              {t("editor.remove")}
            </button>
          )}
        </li>
      ))}
      {b.capacity_changes.map((c, i) => (
        <li key={`cap-${String(i)}`}>
          {t(c.mode === "relative" ? "editor.change_capacity_rel" : "editor.change_capacity_abs", {
            id: c.facility_id,
            service: c.service_id,
            input: t(`editor.input_${c.capacity_input}`),
            amount: c.amount,
          })}{" "}
          {editable && (
            <button
              type="button"
              onClick={() => {
                onRemoveCapacity(i);
              }}
            >
              {t("editor.remove")}
            </button>
          )}
        </li>
      ))}
      {b.new_facilities.map((n, i) => (
        <li key={`new-${n.facility_id}`}>
          {t("editor.change_new", { id: n.facility_id, node: n.node_id })}{" "}
          {editable && (
            <button
              type="button"
              onClick={() => {
                onRemoveNew(i);
              }}
            >
              {t("editor.remove")}
            </button>
          )}
        </li>
      ))}
      {slower.map((g) => (
        <li key={`slow-${g.mode}-${String(g.amount)}`} data-testid="slower-roads">
          {t(`editor.change_slower_${g.mode}`, { ids: g.edges.join(", "), amount: g.amount })}{" "}
          {editable && (
            <button
              type="button"
              onClick={() => {
                onRemoveSlower(g.mode, g.amount);
              }}
            >
              {t("editor.remove")}
            </button>
          )}
        </li>
      ))}
      {network > 0 && (
        <li data-testid="network-changes">{t("editor.change_network", { count: network })}</li>
      )}
      {placeholders > 0 && (
        <li data-testid="recorded-only">
          {t("editor.change_recorded_only", { count: placeholders })}
        </li>
      )}
      {b.closed_edges && (
        <li>
          {t("editor.change_edges", { ids: b.closed_edges.edge_ids.join(", ") })}{" "}
          {Object.keys(b.closed_edges.directions ?? {}).length > 0 && (
            <span data-testid="one-way-closures">
              {t("editor.change_one_way", {
                ids: Object.keys(b.closed_edges.directions ?? {})
                  .sort()
                  .join(", "),
              })}{" "}
            </span>
          )}
          <fieldset className="inline" disabled={!editable}>
            <legend>{t("editor.closed_for")}</legend>
            {(["walk", "car"] as const).map((m) => (
              <label key={m}>
                <input
                  type="checkbox"
                  checked={modes.includes(m)}
                  onChange={(e) => {
                    onModes(e.target.checked ? [...modes, m] : modes.filter((x) => x !== m));
                  }}
                />{" "}
                {label(t, "mode", m)}
              </label>
            ))}
          </fieldset>
        </li>
      )}
    </ul>
  );
}
