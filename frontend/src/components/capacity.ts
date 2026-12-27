import { api, unwrap } from "../api/client";

/** One row of the run table `capacity` (Spec 01 R15, R16), as the model writes it. */
export type CapacityRow = {
  facility_id: string;
  service_id: string;
  source: "bottleneck_rule" | "declared_maximum";
  level: string;
  bottleneck: string | null;
  bottleneck_share: number;
};

/** The capacity rows of a run; empty for a run whose model has no such table. */
export async function capacityRows(runId: string): Promise<CapacityRow[]> {
  const rows = await unwrap(
    api.GET("/runs/{run_id}/tables/{name}", {
      params: { path: { run_id: runId, name: "capacity" } },
    }),
  );
  return rows as CapacityRow[];
}
