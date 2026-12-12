import { useEffect, useState } from "react";

import { api, unwrap, type Schemas } from "../api/client";
import { useT } from "../i18n/context";
import { measure, num } from "./labels";

type Route = Schemas["NearestRouteOut"];
export type UnitRoute = Schemas["UnitRouteOut"];
export type Mode = "walk" | "car";

/** The mode of a travel-time indicator (`travel_time_walk_min` → walk), or null for others. */
export function routeMode(indicator: string): Mode | null {
  const m = /^travel_time_(walk|car)_min$/.exec(indicator);
  return m ? (m[1] as Mode) : null;
}

/**
 * Per unit, the nearest facility and quickest route of a run, with and without its scenario
 * (#254). Computed by the backend on request; `null` while loading or when there is no mode.
 */
export function useUnitRoutes(
  runId: string | undefined,
  service: string,
  mode: Mode | null,
): Map<string, UnitRoute> | null {
  // The answer is kept with its question, so a stale answer is never shown (no reset needed).
  const key = runId && service && mode ? `${runId}|${service}|${mode}` : "";
  const [loaded, setLoaded] = useState<{ key: string; routes: Map<string, UnitRoute> } | null>(
    null,
  );
  useEffect(() => {
    if (!runId || !service || !mode) return;
    let current = true;
    unwrap(
      api.GET("/runs/{run_id}/routes", {
        params: { path: { run_id: runId }, query: { service, mode } },
      }),
    )
      .then((r) => {
        if (current) setLoaded({ key, routes: new Map(r.units.map((u) => [u.unit_id, u])) });
      })
      .catch(() => {
        // The maps still work without routes; the sentence is simply not shown.
      });
    return () => {
      current = false;
    };
  }, [runId, service, mode, key]);
  return loaded && loaded.key === key ? loaded.routes : null;
}

/** "Community centre 1, 30 min"; "the same facility, 66 min" when `same` is that facility. */
export function usePlace(): (route: Route | null | undefined, same?: Route | null) => string {
  const { t, lang } = useT();
  return (route, same) => {
    if (!route) return t("route.place_none");
    const time = `${num(route.travel_time_min, lang)} ${measure(t, "min")}`;
    return same && same.facility_id === route.facility_id
      ? t("route.place_same", { time })
      : t("route.place", { facility: route.facility_name, time });
  };
}
