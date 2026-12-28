import type { Feature, FeatureCollection, Geometry, LineString } from "geojson";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { unwrap } from "../../api/client";
import { hubApi, type Changeset, type HubSchemas } from "../../api/hub";
import { canEdit, useSession } from "../../app/session";
import { formatDateTime } from "../../components/dates";
import { minutes } from "../../components/edges";
import { ErrorMessage } from "../../components/ErrorMessage";
import { label } from "../../components/labels";
import { useT } from "../../i18n/context";
import { MapView, type MapLayer } from "../../map/MapView";
import { COLOURS, edgeStyle, nodePoint } from "../../map/styles";
import { ChangesetView } from "./ChangesetView";
import { EdgeForm } from "./EdgeForm";

type Edge = HubSchemas["EdgeOut"];
type History = HubSchemas["HistoryEntryOut"];

/** Rows of the list shown at once; the search narrows a large network. */
const SHOWN = 50;

function collection(features: Feature[]): FeatureCollection {
  return { type: "FeatureCollection", features };
}

/** The form starts again when the edge or one of its values changes, not before they arrive. */
function formKey(edge: Edge): string {
  return JSON.stringify([
    edge.edge_id,
    edge.travel_time_walk_min,
    edge.travel_time_walk_tf_min,
    edge.travel_time_car_min,
    edge.travel_time_car_tf_min,
    edge.closable,
  ]);
}

/** The first and last point of an edge, named with its two nodes, to show how it is drawn. */
function ends(edge: Edge): Feature[] {
  if (edge.geometry.type !== "LineString") return [];
  const { coordinates } = edge.geometry as unknown as LineString;
  return [
    [edge.from_node_id, coordinates[0]] as const,
    [edge.to_node_id, coordinates[coordinates.length - 1]] as const,
  ].flatMap(([name, at]) =>
    at
      ? [
          {
            type: "Feature" as const,
            properties: { name },
            geometry: { type: "Point" as const, coordinates: at },
          },
        ]
      : [],
  );
}

/**
 * The road network of a municipality in the hub: choose an edge on the map or in the list, see
 * its history and correct its direction, minutes and `closable` (ADR 0024). A correction is a
 * pending changeset, like a facility edit.
 */
export function HubEdgesPage() {
  const { municipalityId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const { t, lang } = useT();
  const { config, user } = useSession();
  const [edges, setEdges] = useState<Edge[] | null>(null);
  const [history, setHistory] = useState<History[]>([]);
  const [filter, setFilter] = useState("");
  const [result, setResult] = useState<Changeset | null>(null);
  const [error, setError] = useState<unknown>(null);
  // Bumped when the changeset shown here is decided, so the edge and its history reload.
  const [decided, setDecided] = useState(0);
  const chosen = params.get("edge");
  const edge = edges?.find((e) => e.edge_id === chosen) ?? null;

  useEffect(() => {
    unwrap(hubApi.GET("/hub/edges", { params: { query: { municipality: municipalityId } } }))
      .then(setEdges)
      .catch(setError);
  }, [municipalityId, decided]);

  useEffect(() => {
    if (!chosen) return;
    let current = true;
    unwrap(hubApi.GET("/hub/edges/{edge_id}/history", { params: { path: { edge_id: chosen } } }))
      .then((found) => {
        if (current) setHistory(found);
      })
      .catch((e: unknown) => {
        if (current) setError(e);
      });
    return () => {
      current = false;
    };
  }, [chosen, decided]);

  const select = useCallback(
    (id: string) => {
      setResult(null);
      setHistory([]);
      setError(null);
      setParams({ edge: id });
    },
    [setParams],
  );

  const mapLayers = useMemo<MapLayer[]>(() => {
    const layers: MapLayer[] = [
      {
        id: "edges",
        data: collection(
          (edges ?? []).map((e) => ({
            type: "Feature",
            properties: e,
            geometry: e.geometry as unknown as Geometry,
          })),
        ),
        style: (f) => ({ ...edgeStyle(f), weight: 5 }),
        tooltip: (f) => {
          const e = f.properties as Edge;
          return `${e.edge_id}: ${e.from_node_id} → ${e.to_node_id}`;
        },
        onSelect: (f) => {
          select((f.properties as Edge).edge_id);
        },
      },
    ];
    if (edge) {
      layers.push({
        id: "chosen",
        interactive: false,
        data: collection([
          { type: "Feature", properties: {}, geometry: edge.geometry as unknown as Geometry },
        ]),
        style: () => ({ color: COLOURS.orange, weight: 8, opacity: 0.9 }),
      });
      layers.push({
        id: "ends",
        interactive: false,
        data: collection(ends(edge)),
        point: nodePoint,
        label: (f) => String(f.properties?.name),
      });
    }
    return layers;
  }, [edges, edge, select]);

  const wanted = filter.trim().toLowerCase();
  const found = (edges ?? []).filter((e) =>
    [e.edge_id, e.from_node_id, e.to_node_id].some((v) => v.toLowerCase().includes(wanted)),
  );
  const shown = found.slice(0, SHOWN);
  const times = (there: number | null, back: number | null) =>
    [there, back].map((v) => (v === null ? "—" : minutes(lang, v))).join(" / ");

  return (
    <section aria-labelledby="edges-title">
      <h2 id="edges-title">{t("hub.edges.title", { municipality: municipalityId })}</h2>
      <p>
        <Link to={`/onboarding/${municipalityId}`}>{t("hub.edges.back")}</Link>
      </p>
      <p>{t("hub.edges.intro")}</p>
      <p className="muted">{t("hub.edges.geometry")}</p>
      <ErrorMessage error={error} />
      {!edges && !error && <p role="status">{t("common.loading")}</p>}
      {edges?.length === 0 && <p className="muted">{t("hub.edges.none")}</p>}
      {edges && edges.length > 0 && (
        <>
          <div className="map-grid">
            <MapView
              label={t("hub.edges.map")}
              layers={mapLayers}
              basemap={config?.basemap ?? "blank"}
            />
            <div className="panel" data-testid="edge-panel">
              {!edge && <p>{t("hub.edges.choose")}</p>}
              {edge && (
                <>
                  <h3>{t("hub.edge.title", { id: edge.edge_id })}</h3>
                  <p>
                    {t("hub.edge.drawn", { start: edge.from_node_id, end: edge.to_node_id })}
                    {edge.length_m !== null &&
                      ` · ${t("hub.edge.length", { length: Math.round(edge.length_m) })}`}
                    {edge.steps && ` · ${t("hub.edge.steps")}`}
                    {edge.corrected_fields.length > 0 && ` · ${t("hub.edge.corrected")}`}
                  </p>
                  {canEdit(user) ? (
                    <EdgeForm
                      key={formKey(edge)}
                      edge={edge}
                      onProposed={(cs) => {
                        setError(null);
                        setResult(cs);
                      }}
                      onError={setError}
                    />
                  ) : (
                    <ul>
                      {(["walk", "car"] as const).map((m) => (
                        <li key={m}>
                          {label(t, "mode", m)}:{" "}
                          {times(edge[`travel_time_${m}_min`], edge[`travel_time_${m}_tf_min`])}
                        </li>
                      ))}
                      <li>
                        {t("attr.closable")}: {edge.closable ? t("common.yes") : t("common.no")}
                      </li>
                    </ul>
                  )}
                </>
              )}
            </div>
          </div>
          {result && (
            <ChangesetView
              changeset={result}
              onChange={(cs) => {
                setResult(cs);
                if (cs.status !== "pending") setDecided((n) => n + 1);
              }}
            />
          )}
          {edge && (
            <>
              <h3>{t("hub.edge.history", { id: edge.edge_id })}</h3>
              {history.length === 0 && <p className="muted">{t("hub.edge.no_history")}</p>}
              <ol data-testid="edge-history">
                {history.map((h) => (
                  <li key={h.changeset_id}>
                    <Link to={`/changesets/${String(h.changeset_id)}`}>
                      {t("hub.edge.history_line", {
                        changeset: h.changeset_id,
                        user: h.created_by_name ?? "—",
                        approver: h.decided_by_name ?? "—",
                        when: formatDateTime(lang, h.decided_at),
                      })}
                    </Link>
                    {h.comment ? ` · ${h.comment}` : ""}
                  </li>
                ))}
              </ol>
            </>
          )}

          <h3>{t("hub.edges.list")}</h3>
          <label>
            {t("hub.edges.search")}{" "}
            <input
              type="search"
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value);
              }}
            />
          </label>
          <p role="status">{t("hub.edges.shown", { shown: shown.length, count: found.length })}</p>
          <div className="table-scroll" tabIndex={0}>
            <table data-testid="edge-list">
              <caption className="sr-only">{t("hub.edges.list")}</caption>
              <thead>
                <tr>
                  <th scope="col">{t("hub.edge")}</th>
                  <th scope="col">{t("attr.from_node_id")}</th>
                  <th scope="col">{t("attr.to_node_id")}</th>
                  <th scope="col">{t("hub.edges.walk")}</th>
                  <th scope="col">{t("hub.edges.car")}</th>
                  <th scope="col">{t("attr.closable")}</th>
                  <th scope="col">{t("hub.edges.corrected")}</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((e) => (
                  <tr key={e.edge_id} data-edge={e.edge_id}>
                    <th scope="row">
                      <button
                        type="button"
                        aria-pressed={e.edge_id === chosen}
                        onClick={() => {
                          select(e.edge_id);
                        }}
                      >
                        {e.edge_id}
                      </button>
                    </th>
                    <td>{e.from_node_id}</td>
                    <td>{e.to_node_id}</td>
                    <td>{times(e.travel_time_walk_min, e.travel_time_walk_tf_min)}</td>
                    <td>{times(e.travel_time_car_min, e.travel_time_car_tf_min)}</td>
                    <td>{e.closable ? t("common.yes") : t("common.no")}</td>
                    <td>{e.corrected_fields.length > 0 ? t("common.yes") : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">{t("hub.edges.times_note")}</p>
        </>
      )}
    </section>
  );
}
