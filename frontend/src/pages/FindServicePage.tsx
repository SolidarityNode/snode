import type { Feature, FeatureCollection } from "geojson";
import { useEffect, useMemo, useState } from "react";

import { api, getCatalog, getLayer, unwrap, type Schemas } from "../api/client";
import { useSession } from "../app/session";
import { ErrorMessage } from "../components/ErrorMessage";
import { Legend } from "../components/Legend";
import { label, measure, num } from "../components/labels";
import { WHOLE_MINUTES, wholeMinutes } from "../components/wholeMinutes";
import { useT, type MessageKey } from "../i18n/context";
import { formatOpeningHours } from "../i18n/openingHours";
import { MapView, type MapLayer } from "../map/MapView";
import {
  NETWORK_COLOUR,
  ORIGIN_COLOUR,
  ROUTE_CASING,
  ROUTE_STYLE,
  SUGGESTED_COLOUR,
  originLayer,
} from "../map/contextLayers";
import { COLOURS, facilityPoint, unitStyle } from "../map/styles";

type Found = Schemas["FoundFacilityOut"];
type Mode = "walk" | "car";
type Day = Schemas["FindServiceOut"]["day"] & string;
const DAYS: Day[] = ["mo", "tu", "we", "th", "fr", "sa", "su"];

/** The weekday key and the time of now, on the user's clock. */
function nowParts(): { day: Day; time: string } {
  const d = new Date();
  const day = DAYS[(d.getDay() + 6) % 7] ?? "mo";
  const pad = (n: number) => String(n).padStart(2, "0");
  return { day, time: `${pad(d.getHours())}:${pad(d.getMinutes())}` };
}

/**
 * Find a service (ADR 0025, stages 1 and 2): the facilities that offer a service, the travel time to
 * each from a chosen spatial unit by a chosen mode, whether each is open at a chosen day and
 * time, and the suggested one: the nearest, or a less burdened one within the minutes the person
 * accepts to go further (OQ-57). Display only: the times and the suggestion come from the
 * backend. No address is asked for or sent.
 */
export function FindServicePage() {
  const { t, lang } = useT();
  const { activeDataVersion: dv, config } = useSession();
  const [catalog, setCatalog] = useState<Schemas["CatalogOut"] | null>(null);
  const [units, setUnits] = useState<{ id: string; name: string }[]>([]);
  const [facilities, setFacilities] = useState<FeatureCollection | null>(null);
  const [edges, setEdges] = useState<FeatureCollection | null>(null);
  const [unitLayer, setUnitLayer] = useState<FeatureCollection | null>(null);
  const [nodes, setNodes] = useState<FeatureCollection | null>(null);
  const [service, setService] = useState("");
  const [unit, setUnit] = useState("");
  const [mode, setMode] = useState<Mode>("walk");
  const [when, setWhen] = useState(nowParts);
  // What is typed in the field of extra minutes; null until then: the municipality's default.
  const [typed, setTyped] = useState<string | null>(null);
  // The last whole minutes typed: the search goes on with them while the field is invalid.
  const [extra, setExtra] = useState<number>();
  const question = useMemo(
    () => ({ service, unit, mode, day: when.day, time: when.time, extra_minutes: extra }),
    [service, unit, mode, when, extra],
  );
  const [reply, setReply] = useState<{
    question: typeof question;
    answer: Schemas["FindServiceOut"];
  } | null>(null);
  // An answer is shown only with its own question, never while another one is on the screen.
  const answer = reply?.question === question ? reply.answer : null;
  const found = answer?.facilities ?? null;
  const answered = reply !== null;
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!dv) return;
    Promise.all([
      getCatalog(dv.id),
      getLayer(dv.id, "spatial_units"),
      getLayer(dv.id, "facilities"),
      getLayer(dv.id, "network_edges").catch(() => null),
      getLayer(dv.id, "network_nodes").catch(() => null),
    ])
      .then(([c, u, f, e, n]) => {
        setNodes(n);
        setCatalog(c);
        setFacilities(f);
        setEdges(e);
        setUnitLayer(u);
        const core = u.features
          .filter((x) => (x.properties as { role?: string } | null)?.role === "core")
          .map((x) => ({
            id: String(x.id ?? ""),
            name: String((x.properties as { name?: string } | null)?.name ?? x.id ?? ""),
          }));
        setUnits(core);
        setService((s) => s || (c.services[0]?.service_id ?? ""));
        setUnit((s) => s || (core[0]?.id ?? ""));
      })
      .catch(setError);
  }, [dv]);

  const invalid = typed !== null && wholeMinutes(typed) === null;
  const minutesInUse = extra ?? reply?.answer.extra_minutes;
  useEffect(() => {
    if (!question.service || !question.unit) return;
    const { extra_minutes, ...rest } = question;
    let current = true;
    unwrap(
      api.GET("/find-service", {
        params: {
          query: { ...rest, ...(extra_minutes === undefined ? {} : { extra_minutes }) },
        },
      }),
    )
      .then((r) => {
        if (current) {
          setReply({ question, answer: r });
          setError(null);
        }
      })
      .catch((e: unknown) => {
        if (current) setError(e);
      });
    return () => {
      current = false;
    };
  }, [question]);

  const route = useMemo(() => answer?.route_edge_ids ?? [], [answer]);
  const byId = useMemo(() => new Map((found ?? []).map((f) => [f.facility_id, f])), [found]);
  const mapLayers = useMemo<MapLayer[]>(() => {
    if (!facilities || !answered) return [];
    const offered: FeatureCollection = {
      type: "FeatureCollection",
      features: facilities.features
        .filter((f) => byId.has(String(f.id ?? "")))
        .map((f): Feature => {
          const row = byId.get(String(f.id ?? ""));
          return {
            ...f,
            properties: { ...(f.properties ?? {}), closed: row?.open === false },
          };
        }),
    };
    const start: FeatureCollection = {
      type: "FeatureCollection",
      features: (unitLayer?.features ?? []).filter((f) => String(f.id ?? "") === unit),
    };
    return [
      // The units for orientation, the starting place outlined, the road network, and then the
      // facilities that offer the service (#252).
      ...(unitLayer
        ? [{ id: "units", data: unitLayer, style: unitStyle, interactive: false }]
        : []),
      {
        id: "start",
        data: start,
        style: () => ({ color: COLOURS.dark, weight: 4, fill: false }),
        interactive: false,
      },
      ...(edges
        ? [
            {
              id: "network",
              data: edges,
              style: () => ({ color: NETWORK_COLOUR, weight: 1.5, opacity: 0.75, dashArray: "" }),
              interactive: false,
            },
          ]
        : []),
      ...(edges && route.length > 0
        ? [
            {
              id: "route-casing",
              data: {
                type: "FeatureCollection" as const,
                features: edges.features.filter((f) => route.includes(String(f.id ?? ""))),
              },
              style: () => ROUTE_CASING,
              interactive: false,
            },
            {
              id: "route",
              data: {
                type: "FeatureCollection" as const,
                features: edges.features.filter((f) => route.includes(String(f.id ?? ""))),
              },
              style: () => ROUTE_STYLE,
              interactive: false,
            },
          ]
        : []),
      ...[originLayer(nodes, unit)].filter((l): l is MapLayer => l !== null),
      {
        id: "offered",
        data: offered,
        point: (f) => {
          // Yellow is the suggested facility, not a colour of the better-to-worse scale (#252).
          const suggested = byId.get(String(f.id ?? ""))?.suggested === true;
          const base = facilityPoint(f, suggested);
          return suggested
            ? { ...base, color: COLOURS.dark, fillColor: SUGGESTED_COLOUR, fillOpacity: 1 }
            : base;
        },
        tooltip: (f) => byId.get(String(f.id ?? ""))?.name ?? String(f.id ?? ""),
      },
    ];
  }, [facilities, answered, byId, unitLayer, edges, unit, nodes, route]);

  if (!dv) {
    return (
      <section>
        <h2>{t("find.title")}</h2>
        <p role="status">{t("study.no_data")}</p>
      </section>
    );
  }

  const serviceName = catalog?.services.find((s) => s.service_id === service)?.name ?? service;
  const unitName = units.find((u) => u.id === unit)?.name ?? unit;
  const minutes = (f: Found): string =>
    f.travel_time_min === null
      ? t("find.unreachable")
      : `${num(f.travel_time_min, lang)} ${measure(t, "min")}`;
  const suggested = found?.find((f) => f.suggested);

  return (
    <section aria-labelledby="find-title">
      <h2 id="find-title">{t("find.title")}</h2>
      <p>{t("find.intro")}</p>
      <ErrorMessage error={error} />
      <fieldset className="selectors">
        <legend>{t("find.choose")}</legend>
        <label>
          {t("results.service")}
          <select
            value={service}
            onChange={(e) => {
              setService(e.target.value);
            }}
          >
            {(catalog?.services ?? []).map((s) => (
              <option key={s.service_id} value={s.service_id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("find.start")}
          <select
            value={unit}
            onChange={(e) => {
              setUnit(e.target.value);
            }}
          >
            {units.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name} ({u.id})
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("find.mode")}
          <select
            value={mode}
            onChange={(e) => {
              setMode(e.target.value as Mode);
            }}
          >
            {(["walk", "car"] as const).map((m) => (
              <option key={m} value={m}>
                {label(t, "mode", m)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("find.day")}
          <select
            value={when.day}
            onChange={(e) => {
              setWhen({ ...when, day: e.target.value as Day });
            }}
          >
            {DAYS.map((d) => (
              <option key={d} value={d}>
                {t(`find.day.${d}` as MessageKey)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("find.time")}
          <input
            type="time"
            required
            value={when.time}
            onChange={(e) => {
              if (e.target.value) setWhen({ ...when, time: e.target.value });
            }}
          />
        </label>
        <button
          type="button"
          onClick={() => {
            setWhen(nowParts());
          }}
        >
          {t("find.now")}
        </button>
        <label>
          {t("find.extra")}
          <input
            {...WHOLE_MINUTES}
            value={typed ?? minutesInUse ?? ""}
            aria-invalid={invalid}
            aria-describedby="find-extra-help"
            onChange={(e) => {
              setTyped(e.target.value);
              setExtra(wholeMinutes(e.target.value) ?? extra);
            }}
          />
        </label>
        <p id="find-extra-help" className="muted">
          {invalid && minutesInUse !== undefined
            ? t("find.extra_invalid", { n: minutesInUse })
            : t("find.extra_help")}
        </p>
      </fieldset>

      {found && (
        <div role="status" data-testid="find-summary" className="panel">
          <p>
            {suggested
              ? t(suggested.less_burdened ? "find.suggested_less_burdened" : "find.suggested_is", {
                  name: suggested.name,
                  time: minutes(suggested),
                  mode: label(t, "mode", mode),
                })
              : found.length === 0
                ? t("find.none_offer", { service: serviceName })
                : t("find.none_open", { service: serviceName, unit: unitName })}
          </p>
          {suggested && answer?.burden_unavailable === "no_run" && (
            <p className="muted">{t("find.burden_no_run")}</p>
          )}
          {suggested && !answer?.burden_unavailable && (answer?.extra_minutes ?? 0) > 0 && (
            <p className="muted">{t("find.burden_estimate")}</p>
          )}
        </div>
      )}

      <div className="map-grid">
        <MapView
          label={t("find.map_label")}
          layers={mapLayers}
          basemap={config?.basemap ?? "blank"}
        />
        <aside className="panel">
          <Legend
            title={t("legend.map_find_title")}
            items={[
              {
                colour: "#ffffff",
                outline: COLOURS.dark,
                label: t("legend.find_start"),
              },
              {
                colour: ORIGIN_COLOUR,
                outline: ORIGIN_COLOUR,
                shape: "dot" as const,
                label: t("legend.origin"),
              },
              { colour: NETWORK_COLOUR, shape: "line" as const, label: t("legend.network") },
              {
                colour: ROUTE_STYLE.color,
                casing: ROUTE_CASING.color,
                shape: "line" as const,
                label: t("legend.find_route"),
              },
              {
                colour: SUGGESTED_COLOUR,
                outline: COLOURS.dark,
                shape: "dot" as const,
                label: t("legend.find_suggested"),
              },
              {
                colour: COLOURS.blue,
                outline: COLOURS.blue,
                shape: "dot" as const,
                label: t("legend.find_open"),
              },
              {
                colour: "#ffffff",
                outline: COLOURS.grey,
                dashed: true,
                shape: "dot" as const,
                label: t("legend.find_closed"),
              },
            ]}
          />
          <p className="muted">{t("find.note")}</p>
        </aside>
      </div>

      {found && found.length > 0 && (
        <div className="table-scroll" tabIndex={0}>
          <table data-testid="find-list">
            <caption>{t("find.list", { service: serviceName })}</caption>
            <thead>
              <tr>
                <th scope="col">{t("find.col_facility")}</th>
                <th scope="col">{t("find.col_time")}</th>
                <th scope="col">{t("find.col_state")}</th>
                <th scope="col">{t("find.col_hours")}</th>
              </tr>
            </thead>
            <tbody>
              {found.map((f) => (
                <tr key={f.facility_id} data-facility={f.facility_id}>
                  <th scope="row">
                    {f.name}
                    {f.suggested && (
                      <>
                        {" "}
                        <span className="badge badge--succeeded" data-testid="suggested">
                          {t("find.suggested")}
                        </span>
                        {f.less_burdened && (
                          <>
                            {" "}
                            <span className="badge" data-testid="less-burdened">
                              {t("find.less_burdened")}
                            </span>
                          </>
                        )}
                      </>
                    )}
                  </th>
                  <td>{minutes(f)}</td>
                  <td>
                    {f.open === null
                      ? t("find.hours_unknown")
                      : f.open
                        ? t("find.open")
                        : t("find.closed")}
                  </td>
                  <td>{f.opening_hours ? formatOpeningHours(f.opening_hours, t) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
