import { api, unwrap } from "../api/client";

/**
 * The network edges that a scenario version closes (#252), to draw them on its results maps.
 * An empty set when the version cannot be read (for example a private scenario of someone else):
 * the map then shows the network without closures, which never blocks the results.
 */
export async function closedRoads(scenarioId: string, version: number): Promise<Set<string>> {
  try {
    const found = await unwrap(
      api.GET("/scenarios/{scenario_id}/versions/{version}", {
        params: { path: { scenario_id: scenarioId, version } },
      }),
    );
    return new Set(found.body.closed_edges?.edge_ids ?? []);
  } catch {
    return new Set();
  }
}
