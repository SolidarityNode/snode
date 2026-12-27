import type { Feature, FeatureCollection, Point } from "geojson";
import { useEffect, useMemo, useState } from "react";

import { getCatalog, getLayer, getTransit, type Schemas } from "../api/client";
import { useSession } from "../app/session";
import { ErrorMessage } from "../components/ErrorMessage";
import { CurrentCapacity } from "../components/FacilityCapacity";
import { Legend } from "../components/Legend";
import { label } from "../components/labels";
import { useT } from "../i18n/context";
import { MapView, type MapLayer } from "../map/MapView";
import {
  COLOURS,
  edgeStyle,
  facilityPoint,
  nodePoint,
  qualityOverlay,
  stopPoint,
  transitLineStyle,
  unitStyle,
  ZONE_LINES,
  zoneStyle,
} from "../map/styles";
import { formatDate } from "../components/dates";
import { platformText } from "../i18n/server";
import { formatDays, formatOpeningHours, openingDays } from "../i18n/openingHours";

const LAYERS = [
  "municipalities",
  "spatial_units",
  "network_edges",
  "network_nodes",
  "facilities",
  "transit_stops",
  "zones",
] as const;
type LayerName = (typeof LAYERS)[number];

const HIDDEN = new Set([
  "population",
  "population_total",
  "services",
  "edge_effect_neighbours",
  "processing_note",
  "operating_hours",
  "operating_hours_pattern",
]);
/** Display order of attributes; others follow alphabetically. */
const ORDER = [
  "unit_id",
  "facility_id",
  "edge_id",
  "node_id",
  "zone_id",
  "municipality_id",
  "name",
  "facility_type",
  "role",
  "quality",
  "valid_from",
  "valid_to",
  "closed",
];
/** Capacity fields of a facility and service, and the source-ladder key of each (OQ-42). */
const INPUTS = [
  ["places", "places"],
  ["staff", "staff"],
  ["staff_hours_week", "staff"],
  ["opening_hours", "opening_hours"],
  ["declared_max_week", "declared_max_week"],
  ["throughput", null],
] as const;
type ServiceFields = Partial<Record<(typeof INPUTS)[number][0], number | string | null>> & {
  opening_hours_week?: number | null;
  sources?: Record<string, string>;
};

function rank(key: string): number {
  const i = ORDER.indexOf(key);
  return i === -1 ? ORDER.length : i;
}

export function StudyAreaPage() {
  const { t, lang } = useT();
  const { activeDataVersion: dv, config } = useSession();
  const [layers, setLayers] = useState<Partial<Record<LayerName, FeatureCollection>>>({});
  const [selected, setSelected] = useState<{ layer: LayerName; feature: Feature } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [lines, setLines] = useState<Schemas["TransitLineOut"][]>([]);
  const [services, setServices] = useState<Schemas["CatalogOut"]["services"]>([]);

  useEffect(() => {
    if (!dv) return;
    Promise.all(LAYERS.map((l) => getLayer(dv.id, l)))
      .then((all) => {
        setLayers(Object.fromEntries(LAYERS.map((l, i) => [l, all[i]])));
      })
      .catch(setError);
    getTransit(dv.id).then(setLines).catch(setError);
    getCatalog(dv.id)
      .then((c) => {
        setServices(c.services);
      })
      .catch(setError);
  }, [dv]);

  const mapLayers = useMemo<MapLayer[]>(() => {
    const out: MapLayer[] = [];
    const select = (layer: LayerName) => (feature: Feature) => {
      setSelected({ layer, feature });
    };
    const name = (f: Feature) => String(f.id ?? "");
    if (layers.spatial_units) {
      out.push({
        id: "units",
        data: layers.spatial_units,
        style: unitStyle,
        tooltip: name,
        onSelect: select("spatial_units"),
      });
      out.push({
        id: "quality",
        data: layers.spatial_units,
        style: qualityOverlay,
        interactive: false,
      });
    }
    if (layers.zones && layers.zones.features.length > 0) {
      out.push({
        id: "zones",
        data: layers.zones,
        style: zoneStyle,
        tooltip: (f) =>
          label(t, "zone_type", String((f.properties as { zone_type?: string }).zone_type)),
        onSelect: select("zones"),
      });
    }
    if (layers.network_edges) {
      out.push({
        id: "edges",
        data: layers.network_edges,
        style: (f) => edgeStyle(f),
        tooltip: name,
        onSelect: select("network_edges"),
      });
    }
    if (layers.network_nodes) {
      out.push({
        id: "nodes",
        data: layers.network_nodes,
        point: () => nodePoint(),
        tooltip: name,
        onSelect: select("network_nodes"),
      });
    }
    if (layers.transit_stops && lines.length > 0) {
      // Each line drawn stop to stop, along its outward direction (display only).
      const at = new Map(
        layers.transit_stops.features.map((f) => [String(f.id), (f.geometry as Point).coordinates]),
      );
      out.push({
        id: "transit-lines",
        data: {
          type: "FeatureCollection",
          features: lines.map((line) => ({
            type: "Feature",
            id: line.route_id,
            properties: {},
            geometry: {
              type: "LineString",
              coordinates: line.stops.flatMap((s) => {
                const c = at.get(s.stop_id);
                return c ? [c] : [];
              }),
            },
          })),
        },
        style: transitLineStyle,
        tooltip: (f) => {
          const line = lines.find((l) => l.route_id === f.id);
          return line
            ? t("study.transit_line", { name: line.short_name, long_name: line.long_name })
            : "";
        },
      });
    }
    if (layers.transit_stops) {
      out.push({
        id: "stops",
        data: layers.transit_stops,
        point: () => stopPoint(),
        tooltip: (f) => String((f.properties as { name?: string } | null)?.name ?? f.id ?? ""),
        onSelect: select("transit_stops"),
      });
    }
    if (layers.facilities) {
      out.push({
        id: "facilities",
        data: layers.facilities,
        point: (f) => facilityPoint(f),
        tooltip: name,
        onSelect: select("facilities"),
      });
    }
    // The selected feature, outlined along its own shape (not the browser's focus box) (#252).
    if (selected) {
      const one: FeatureCollection = { type: "FeatureCollection", features: [selected.feature] };
      out.push(
        selected.layer === "facilities" ||
          selected.layer === "network_nodes" ||
          selected.layer === "transit_stops"
          ? {
              id: "selected",
              data: one,
              point: () => ({ radius: 12, color: COLOURS.dark, weight: 3, fill: false }),
              interactive: false,
            }
          : {
              id: "selected",
              data: one,
              style: () => ({
                color: COLOURS.dark,
                weight: selected.layer === "network_edges" ? 7 : 4,
                opacity: selected.layer === "network_edges" ? 0.5 : 1,
                fill: false,
              }),
              interactive: false,
            },
      );
    }
    return out;
  }, [layers, lines, selected, t]);

  if (!dv) {
    return (
      <section>
        <h2>{t("study.title")}</h2>
        <p role="status">{t("study.no_data")}</p>
      </section>
    );
  }

  const municipalities = [
    ...((dv.study_area.core_municipalities as string[] | undefined) ?? []).map((m) => [m, "core"]),
    ...((dv.study_area.buffer_municipalities as string[] | undefined) ?? []).map((m) => [
      m,
      "buffer",
    ]),
  ];
  const layerNames = ["boundaries", "population", "network", "facilities", "transit"];

  return (
    <section aria-labelledby="study-title">
      <h2 id="study-title">{t("study.title")}</h2>
      <p>
        {t("study.package", {
          package: dv.package_id,
          version: dv.version,
          created: formatDate(lang, dv.created),
        })}
        {dv.synthetic && <strong> {t("study.synthetic")}</strong>}
      </p>
      {dv.edge_effect_units.length > 0 && (
        <p className="banner banner--warning" role="note">
          {t("study.edge_effect", { units: dv.edge_effect_units.join(", ") })}
        </p>
      )}
      <ErrorMessage error={error} />
      <div className="map-grid">
        <MapView
          label={t("study.map_label")}
          layers={mapLayers}
          basemap={config?.basemap ?? "blank"}
        />
        <aside aria-live="polite" className="panel">
          <h3>{t("study.selected")}</h3>
          {selected ? (
            <>
              <FeatureAttributes layer={selected.layer} feature={selected.feature} />
              {selected.layer === "facilities" && (
                <CurrentCapacity
                  key={dv.id}
                  dataVersionId={dv.id}
                  facilityId={String(selected.feature.id)}
                  services={services}
                />
              )}
            </>
          ) : (
            <p>{t("study.select_hint")}</p>
          )}
        </aside>
      </div>
      <Legend
        title={t("legend.title")}
        items={[
          { colour: "#cfe3f1", label: t("legend.core_unit") },
          {
            colour: "#d9d9d9",
            outline: COLOURS.grey,
            dashed: true,
            label: t("legend.buffer_unit"),
          },
          { pattern: "hatch", label: t("legend.estimated") },
          { pattern: "dots", label: t("legend.open_data") },
          { colour: "#cfe3f1", outline: COLOURS.purple, label: t("legend.edge_effect") },
          ...(layers.zones && layers.zones.features.length > 0
            ? Object.entries(ZONE_LINES).map(([zone, line]) => ({
                colour: line.color,
                shape: "line" as const,
                dash: line.legend,
                label: t("legend.zone", { zone: label(t, "zone_type", zone) }),
              }))
            : []),
          { colour: COLOURS.dark, shape: "line", label: t("legend.network") },
          { colour: COLOURS.dark, shape: "line", steps: true, label: t("legend.steps") },
          { colour: COLOURS.dark, outline: COLOURS.dark, shape: "dot", label: t("legend.node") },
          ...(lines.length > 0
            ? [
                { colour: COLOURS.green, shape: "line" as const, label: t("legend.transit_line") },
                {
                  colour: "#ffffff",
                  outline: COLOURS.green,
                  shape: "dot" as const,
                  label: t("legend.stop"),
                },
              ]
            : []),
          {
            colour: COLOURS.blue,
            outline: COLOURS.blue,
            shape: "dot",
            label: t("legend.facility_verified"),
          },
          {
            colour: "#ffffff",
            outline: COLOURS.grey,
            dashed: true,
            shape: "dot",
            label: t("legend.facility_closed"),
          },
        ]}
      />
      <h3>{t("study.transit_title")}</h3>
      {lines.length === 0 ? (
        <p>{t("study.transit_none")}</p>
      ) : (
        <ul data-testid="transit-lines">
          {lines.map((line) => (
            <li key={line.route_id}>
              <strong>
                {t("study.transit_line", { name: line.short_name, long_name: line.long_name })}
              </strong>
              <br />
              {t("study.transit_days", {
                days: formatDays(line.days, t),
                trips: String(line.trips_per_week),
              })}
              <br />
              {t("study.transit_stops", { stops: line.stops.map((s) => s.name).join(" – ") })}
            </li>
          ))}
        </ul>
      )}
      <h3>{t("study.coverage_title")}</h3>
      <div className="table-scroll" tabIndex={0}>
        <table>
          <caption className="sr-only">{t("study.coverage_title")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("study.municipality")}</th>
              <th scope="col">{t("study.role")}</th>
              {layerNames.map((l) => (
                <th scope="col" key={l}>
                  {label(t, "layer", l)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {municipalities.map(([m, role]) => (
              <tr key={m}>
                <th scope="row">{m}</th>
                <td>{label(t, "place.municipality", role)}</td>
                {layerNames.map((l) => {
                  const c = dv.coverage.find((x) => x.municipality_id === m && x.layer === l);
                  return (
                    <td key={l} className={`coverage coverage--${c?.status ?? "missing"}`}>
                      {label(t, "coverage", c?.status ?? "missing")}
                      {c && <span className="muted"> ({platformText(t, c.layer_version)})</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>{t("study.features_title")}</h3>
      {(
        [
          "spatial_units",
          "facilities",
          "network_edges",
          "network_nodes",
          "transit_stops",
          "zones",
        ] as const
      ).map((l) => (
        <details key={l}>
          <summary>
            {label(t, "layer", l)} ({layers[l]?.features.length ?? 0})
          </summary>
          <ul className="feature-list">
            {layers[l]?.features.map((f) => (
              <li key={String(f.id)}>
                <button
                  type="button"
                  onClick={() => {
                    setSelected({ layer: l, feature: f });
                  }}
                >
                  {String(f.id)} · {(f.properties as { name?: string } | null)?.name ?? ""}
                </button>
              </li>
            ))}
          </ul>
        </details>
      ))}
      <h3>{t("study.changelog")}</h3>
      <ul>
        {dv.changelog.map((c) => (
          <li key={String(c.version)}>
            <strong>{String(c.version)}</strong> ({formatDate(lang, String(c.date))}):{" "}
            {String(c.changes)}
          </li>
        ))}
      </ul>
      <p className="muted">
        {t("study.processing_notes", { notes: dv.processing_notes.join(", ") })}
      </p>
      {dv.layer_licences && dv.layer_licences.length > 0 && (
        <div className="table-scroll" tabIndex={0}>
          <table data-testid="layer-licences">
            <caption>{t("study.licences_title")}</caption>
            <thead>
              <tr>
                <th scope="col">{t("study.layer")}</th>
                <th scope="col">{t("study.licence")}</th>
                <th scope="col">{t("study.attribution")}</th>
              </tr>
            </thead>
            <tbody>
              {dv.layer_licences.map((l) => (
                <tr key={l.layer}>
                  <th scope="row">{label(t, "layer", l.layer)}</th>
                  <td>{l.licence}</td>
                  <td>{l.attribution}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function show(value: unknown): string {
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return value.toString();
  return JSON.stringify(value);
}

function FeatureAttributes({ layer, feature }: { layer: LayerName; feature: Feature }) {
  const { t } = useT();
  const props = (feature.properties ?? {}) as Record<string, unknown>;
  const neighbours = (props.edge_effect_neighbours as string[] | undefined) ?? [];
  return (
    <div data-testid="feature-attributes">
      <p>
        <strong>{label(t, "layer_one", layer)}</strong> {String(feature.id)}
      </p>
      {props.edge_effect_warning === true && (
        <p className="banner banner--warning">
          {neighbours
            .map((municipality) => t("study.edge_effect_unit", { municipality }))
            .join(" ")}
        </p>
      )}
      <dl>
        {Object.entries(props)
          .filter(([k]) => !HIDDEN.has(k) && !k.startsWith("edge_effect"))
          .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
          .map(([k, v]) => (
            <div key={k} className="dl-row">
              <dt>{label(t, "attr", k)}</dt>
              <dd>
                {v === null
                  ? "—"
                  : k === "role"
                    ? label(
                        t,
                        layer === "municipalities" ? "place.municipality" : "place.feature",
                        show(v),
                      )
                    : k === "quality"
                      ? label(t, k, show(v))
                      : k === "kind" && layer === "network_nodes"
                        ? label(t, "node_kind", show(v))
                        : k === "zone_type"
                          ? label(t, "zone_type", show(v))
                          : show(v)}
              </dd>
            </div>
          ))}
        {typeof props.operating_hours_pattern === "string" && (
          <div className="dl-row">
            <dt>{label(t, "attr", "operating_hours")}</dt>
            <dd>
              <OpeningDays pattern={props.operating_hours_pattern} />
            </dd>
          </div>
        )}
        {props.services !== undefined && (
          <div className="dl-row">
            <dt>{label(t, "attr", "services")}</dt>
            <dd>
              <ul>
                {Object.entries(props.services as Record<string, ServiceFields>).map(([s, c]) => (
                  <li key={s}>
                    {s}:{" "}
                    {INPUTS.map(([k, source]) => {
                      const v = c[k];
                      const value =
                        v === null || v === undefined
                          ? "—"
                          : k === "opening_hours"
                            ? `${formatOpeningHours(String(v), t)} (${String(c.opening_hours_week ?? "—")} ${label(t, "attr", "opening_hours_week")})`
                            : String(v);
                      const level = source ? c.sources?.[source] : undefined;
                      const from = level
                        ? ` (${label(t, "attr", "source")}: ${label(t, "source", level)})`
                        : "";
                      return `${label(t, "attr", k)} ${value}${from}`;
                    }).join(", ")}
                  </li>
                ))}
              </ul>
            </dd>
          </div>
        )}
        {typeof props.population_total === "number" && (
          <div className="dl-row">
            <dt>{label(t, "attr", "population_total")}</dt>
            <dd>{props.population_total}</dd>
          </div>
        )}
        {props.population !== undefined && (
          <div className="dl-row">
            <dt>{label(t, "attr", "population")}</dt>
            <dd>
              {Object.entries(props.population as Record<string, number>)
                .map(([g, n]) => `${g}: ${String(n)}`)
                .join(", ")}
            </dd>
          </div>
        )}
      </dl>
    </div>
  );
}

/** A facility's opening hours, one row per day of the week, closed days included (OQ-39). */
function OpeningDays({ pattern }: { pattern: string }) {
  const { t } = useT();
  const days = openingDays(pattern, t);
  if (!days) return <>{pattern}</>;
  return (
    <table data-testid="opening-days">
      <thead>
        <tr>
          <th scope="col">{t("study.hours_day")}</th>
          <th scope="col">{t("study.hours_hours")}</th>
        </tr>
      </thead>
      <tbody>
        {days.map((d) => (
          <tr key={d.day}>
            <th scope="row">{d.day}</th>
            <td>{d.hours}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
