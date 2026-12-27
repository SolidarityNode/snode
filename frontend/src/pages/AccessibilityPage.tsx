import type { Feature, FeatureCollection } from "geojson";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";

import { api, getCatalog, getLayer, unwrap, type Schemas } from "../api/client";
import { useSession } from "../app/session";
import { ErrorMessage } from "../components/ErrorMessage";
import { capacityRows, type CapacityRow } from "../components/capacity";
import { ServiceCapacity } from "../components/FacilityCapacity";
import { label } from "../components/labels";
import { ALL_RESIDENTS } from "../components/selection";
import { WalkingSlopeNote } from "../components/WalkingSlopeNote";
import { WeightFormNote } from "../components/WeightFormNote";
import { useT } from "../i18n/context";
import {
  CATEGORIES,
  coverageUnitStyle,
  facilityMark,
  FACILITY_RING,
  SYMBOL,
  isCategory,
  percent,
  UNIT_FILL,
  type Category,
} from "../map/coverage";
import { MapView, type MapLayer } from "../map/MapView";

type Run = Schemas["RunOut"];
type Row = Schemas["ResultRow"];
type TableRow = Record<string, unknown>;

/** Modes of the accessibility indicators (`accessibility_<mode>`, OQ-46); staff = fastest. */
const MODES = ["walk", "car", "staff"] as const;
type Mode = (typeof MODES)[number];

function str(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function numOrNull(value: unknown): number | null {
  return typeof value === "number" ? value : null;
}

function category(value: unknown): Category | null {
  return isCategory(value) ? value : null;
}

async function table(
  runId: string,
  name: "coverage_categories" | "facility_coverage" | "nearest_facility",
): Promise<TableRow[]> {
  return await unwrap(
    api.GET("/runs/{run_id}/tables/{name}", { params: { path: { run_id: runId, name } } }),
  );
}

/**
 * Accessibility maps of a Paper 1 run (#85; Spec 01 R14, OQ-46): per service, group and mode,
 * each spatial unit tinted by the most likely category of its demand coverage, and each facility
 * ringed by the category of its own coverage. The backend computes every number and category;
 * this page only draws them, with a table as the text alternative.
 */
export function AccessibilityPage() {
  const { t, lang } = useT();
  const { runId = "" } = useParams();
  const { config } = useSession();
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [units, setUnits] = useState<FeatureCollection | null>(null);
  const [facilities, setFacilities] = useState<FeatureCollection | null>(null);
  const [catalog, setCatalog] = useState<Schemas["CatalogOut"] | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [categories, setCategories] = useState<TableRow[]>([]);
  const [facilityRows, setFacilityRows] = useState<TableRow[]>([]);
  const [nearest, setNearest] = useState<TableRow[]>([]);
  const [capacity, setCapacity] = useState<CapacityRow[]>([]);
  const [service, setService] = useState("");
  const [group, setGroup] = useState(ALL_RESIDENTS);
  const [mode, setMode] = useState<Mode>("walk");
  const [selected, setSelected] = useState<{ kind: "unit" | "facility"; id: string } | null>(null);

  useEffect(() => {
    let current = true;
    unwrap(api.GET("/runs/{run_id}", { params: { path: { run_id: runId } } }))
      .then(async (r) => {
        const [u, f, c, res, cat, fac, near, cap] = await Promise.all([
          getLayer(r.data_version_id, "spatial_units"),
          getLayer(r.data_version_id, "facilities"),
          getCatalog(r.data_version_id),
          unwrap(api.GET("/runs/{run_id}/results", { params: { path: { run_id: r.id } } })),
          table(r.id, "coverage_categories"),
          table(r.id, "facility_coverage"),
          table(r.id, "nearest_facility"),
          capacityRows(r.id),
        ]);
        if (!current) return;
        setRun(r);
        setUnits(u);
        setFacilities(f);
        setCatalog(c);
        setRows(res.filter((x) => x.indicator.startsWith("accessibility_")));
        setCategories(cat);
        setFacilityRows(fac);
        setNearest(near);
        setCapacity(cap);
        setService((s) => s || (c.services[0]?.service_id ?? ""));
      })
      .catch((e: unknown) => {
        if (current) setError(e);
      });
    return () => {
      current = false;
    };
  }, [runId]);

  // The modes this service has: walking and car, or the staff's fastest mode (OQ-46).
  const modes = useMemo<Mode[]>(() => {
    const found = new Set(
      categories.filter((r) => r.service_id === service).map((r) => str(r.indicator)),
    );
    return MODES.filter((m) => found.has(`accessibility_${m}`));
  }, [categories, service]);
  const shownMode: Mode = modes.includes(mode) ? mode : (modes[0] ?? "walk");
  const indicator = `accessibility_${shownMode}`;

  const unitRows = useMemo(() => {
    const out = new Map<string, { row: Row; category: Category | null; shares: TableRow }>();
    const cats = new Map(
      categories
        .filter(
          (r) => r.service_id === service && r.group_id === group && r.indicator === indicator,
        )
        .map((r) => [str(r.unit_id), r]),
    );
    for (const row of rows) {
      if (row.service_id !== service || row.group_id !== group || row.indicator !== indicator)
        continue;
      const c = cats.get(row.unit_id);
      out.set(row.unit_id, { row, category: category(c?.category), shares: c ?? {} });
    }
    return out;
  }, [rows, categories, service, group, indicator]);

  const facilityById = useMemo(
    () =>
      new Map(
        facilityRows.filter((r) => r.service_id === service).map((r) => [str(r.facility_id), r]),
      ),
    [facilityRows, service],
  );
  const names = useMemo(() => {
    const out = new Map<string, string>();
    for (const f of [...(units?.features ?? []), ...(facilities?.features ?? [])]) {
      out.set(String(f.id ?? ""), String((f.properties as { name?: string } | null)?.name ?? f.id));
    }
    return out;
  }, [units, facilities]);

  const name = useCallback((id: string) => names.get(id) ?? id, [names]);

  const layers = useMemo<MapLayer[]>(() => {
    if (!units || !facilities) return [];
    const offered: FeatureCollection = {
      type: "FeatureCollection",
      features: facilities.features.filter((f) => facilityById.has(String(f.id ?? ""))),
    };
    const entry = (f: Feature) => unitRows.get(String(f.id ?? ""));
    return [
      {
        id: "units",
        data: units,
        style: (f) =>
          coverageUnitStyle(entry(f)?.category ?? null, entry(f)?.row.edge_effect_warning === true),
        label: (f) => {
          const e = entry(f);
          return e ? percent(e.row.median, lang) : null;
        },
        onSelect: (f) => {
          if (entry(f)) setSelected({ kind: "unit", id: String(f.id ?? "") });
        },
      },
      {
        id: "facilities",
        data: offered,
        icon: (f) => facilityMark(category(facilityById.get(String(f.id ?? ""))?.category)),
        tooltip: (f) => {
          const r = facilityById.get(String(f.id ?? ""));
          return `${name(String(f.id ?? ""))}: ${
            r?.reached === false ? t("access.not_reached") : percent(numOrNull(r?.median), lang)
          }`;
        },
        onSelect: (f) => {
          setSelected({ kind: "facility", id: String(f.id ?? "") });
        },
      },
    ];
  }, [units, facilities, unitRows, facilityById, lang, name, t]);

  if (error) return <ErrorMessage error={error} />;
  if (!run || !catalog || !units) return <p>{t("common.loading")}</p>;

  const serviceName = catalog.services.find((s) => s.service_id === service)?.name ?? service;
  const groupName =
    group === ALL_RESIDENTS
      ? t("results.all_residents")
      : (catalog.groups.find((g) => g.group_id === group)?.name ?? group);
  const interval = (row: Partial<Record<"median" | "low" | "high", unknown>>) =>
    t("access.value", {
      median: percent(numOrNull(row.median), lang),
      low: percent(numOrNull(row.low), lang),
      high: percent(numOrNull(row.high), lang),
    });
  const near = (unit: string, m: string) =>
    nearest.find((r) => r.unit_id === unit && r.service_id === service && r.mode === m);
  const minutes = (value: unknown) =>
    typeof value === "number" ? t("access.minutes", { minutes: Math.round(value) }) : "—";
  // Car times vary with traffic and parking (OQ-53): the median and, when it is wider than a
  // minute, the 5–95 % range of the facility nearest in most draws.
  const span = (row: TableRow, way: "outward" | "return") => {
    const low = row[`${way}_low_min`];
    const high = row[`${way}_high_min`];
    const value = row[`${way}_min`];
    if (
      typeof value === "number" &&
      typeof low === "number" &&
      typeof high === "number" &&
      Math.round(low) !== Math.round(high)
    ) {
      return t("access.minutes_range", {
        minutes: Math.round(value),
        low: Math.round(low),
        high: Math.round(high),
      });
    }
    return minutes(value);
  };
  const ordered = [...unitRows.values()].sort((a, b) => a.row.unit_id.localeCompare(b.row.unit_id));
  const selectedUnit = selected?.kind === "unit" ? unitRows.get(selected.id) : undefined;
  const selectedFacility =
    selected?.kind === "facility" ? facilityById.get(selected.id) : undefined;
  const selectedCapacity = selectedFacility
    ? capacity.find((r) => r.facility_id === selected?.id && r.service_id === service)
    : undefined;
  // The source level of every capacity input the package gives for the facility (OQ-42).
  const inputSources = Object.entries(
    (
      facilities?.features.find((f) => String(f.id ?? "") === selected?.id)?.properties as
        { services?: Record<string, { sources?: Record<string, string> }> } | null | undefined
    )?.services?.[service]?.sources ?? {},
  )
    .filter(([, level]) => level)
    .map(([input, level]) => `${label(t, "attr", input)}: ${label(t, "source", level)}`)
    .join(", ");

  return (
    <section>
      <h1>{t("access.title")}</h1>
      <p>
        <Link to={`/runs/${run.id}`}>{t("access.back_to_run")}</Link>
      </p>
      <WeightFormNote form={run.w_form} />
      <WalkingSlopeNote diagnostics={run.diagnostics} />
      <p>{t("access.intro")}</p>

      <fieldset className="selectors">
        <legend>{t("results.selectors")}</legend>
        <label>
          {t("results.service")}
          <select
            value={service}
            onChange={(e) => {
              setService(e.target.value);
              setSelected(null);
            }}
          >
            {catalog.services.map((s) => (
              <option key={s.service_id} value={s.service_id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("results.group")}
          <select
            value={group}
            onChange={(e) => {
              setGroup(e.target.value);
            }}
          >
            {run.all_residents && (
              <option value={ALL_RESIDENTS}>{t("results.all_residents")}</option>
            )}
            {catalog.groups.map((g) => (
              <option key={g.group_id} value={g.group_id}>
                {g.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("access.mode")}
          <select
            value={shownMode}
            onChange={(e) => {
              setMode(e.target.value as Mode);
            }}
          >
            {modes.map((m) => (
              <option key={m} value={m}>
                {label(t, "access.mode", m)}
              </option>
            ))}
          </select>
        </label>
      </fieldset>

      {modes.length === 0 ? (
        <p data-testid="access-none">{t("access.none")}</p>
      ) : (
        <div className="map-grid">
          <div>
            <MapView
              label={t("access.map_label", { service: serviceName, group: groupName })}
              layers={layers}
              basemap={config?.basemap ?? "blank"}
            />
            <figure className="legend" data-testid="access-legend">
              <figcaption>{t("access.legend_units")}</figcaption>
              <ul>
                {CATEGORIES.map((c) => (
                  <li key={c}>
                    <span className="swatch" style={{ background: UNIT_FILL[c] }} />
                    {label(t, "access.category", c)}
                  </li>
                ))}
                <li>
                  <span className="swatch swatch--not-reported" />
                  {t("legend.not_reported")}
                </li>
              </ul>
              <figcaption>{t("access.legend_facilities")}</figcaption>
              <ul>
                {CATEGORIES.map((c) => (
                  <li key={c}>
                    <FacilityMark category={c} />
                    {label(t, "access.category", c)}
                  </li>
                ))}
                <li>
                  <FacilityMark category={null} />
                  {t("access.not_reached")}
                </li>
              </ul>
              <p className="muted">{t("access.legend_note")}</p>
            </figure>
          </div>
          <aside data-testid="access-details" aria-live="polite">
            <h2>{t("access.details")}</h2>
            {selectedUnit ? (
              <>
                <h3>{name(selectedUnit.row.unit_id)}</h3>
                <p>
                  {t("access.unit_coverage")}: {interval(selectedUnit.row)}
                </p>
                {selectedUnit.category && (
                  <p>
                    {t("access.most_likely", {
                      category: label(t, "access.category", selectedUnit.category),
                      share: percent(
                        numOrNull(selectedUnit.shares[`p_${selectedUnit.category}`]),
                        lang,
                      ),
                    })}
                  </p>
                )}
                {(["walk", "car"] as const).map((m) => {
                  const n = near(selectedUnit.row.unit_id, m);
                  return (
                    <p key={m}>
                      {label(t, "access.mode", m)}:{" "}
                      {n?.facility_id
                        ? t("access.nearest", {
                            facility: name(str(n.facility_id)),
                            outward: span(n, "outward"),
                            back: span(n, "return"),
                          }) +
                          (typeof n.nearest_share === "number" && n.nearest_share < 1
                            ? ` ${t("access.nearest_share", { share: percent(n.nearest_share, lang) })}`
                            : "")
                        : t("access.no_facility")}
                    </p>
                  );
                })}
                {run.diagnostics?.walking_slope !== undefined && (
                  <p className="muted">{t("access.walk_mean")}</p>
                )}
              </>
            ) : selectedFacility ? (
              <>
                <h3>{name(str(selectedFacility.facility_id))}</h3>
                <p>
                  {t("access.facility_coverage")}:{" "}
                  {selectedFacility.reached === false
                    ? t("access.not_reached")
                    : interval(selectedFacility)}
                </p>
                {selectedCapacity && (
                  <div data-testid="facility-capacity">
                    <h4>{t("capacity.title")}</h4>
                    <ServiceCapacity
                      row={selectedCapacity}
                      run={run}
                      serviceUnit={
                        catalog.services.find((s) => s.service_id === service)?.service_unit
                      }
                    />
                    {inputSources && <p>{t("capacity.input_sources", { list: inputSources })}</p>}
                  </div>
                )}
              </>
            ) : (
              <p className="muted">{t("access.details_hint")}</p>
            )}
          </aside>
        </div>
      )}

      {modes.length > 0 && (
        <>
          <div className="table-scroll" tabIndex={0}>
            <table data-testid="access-units">
              <caption>
                {t("access.table_units", { service: serviceName, group: groupName })}
              </caption>
              <thead>
                <tr>
                  <th>{t("access.unit")}</th>
                  <th>{t("access.unit_coverage")}</th>
                  <th>{t("access.category")}</th>
                </tr>
              </thead>
              <tbody>
                {ordered.map(({ row, category: c }) => (
                  <tr key={row.unit_id}>
                    <td>{name(row.unit_id)}</td>
                    <td>{interval(row)}</td>
                    <td>{c ? label(t, "access.category", c) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="table-scroll" tabIndex={0}>
            <table data-testid="access-facilities">
              <caption>{t("access.table_facilities", { service: serviceName })}</caption>
              <thead>
                <tr>
                  <th>{t("access.facility")}</th>
                  <th>{t("access.facility_coverage")}</th>
                  <th>{t("access.category")}</th>
                </tr>
              </thead>
              <tbody>
                {[...facilityById.values()].map((r) => {
                  const c = category(r.category);
                  return (
                    <tr key={str(r.facility_id)}>
                      <td>{name(str(r.facility_id))}</td>
                      <td>{r.reached === false ? t("access.not_reached") : interval(r)}</td>
                      <td>{c ? label(t, "access.category", c) : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

/** The facility mark of the legend, drawn like the one on the map. */
function FacilityMark({ category }: { category: Category | null }) {
  return (
    <span
      className="facility-mark"
      aria-hidden="true"
      style={{
        borderColor: category ? FACILITY_RING[category] : "#7a7a7a",
        borderStyle: category ? "solid" : "dashed",
      }}
    >
      {category ? SYMBOL[category] : "–"}
    </span>
  );
}
