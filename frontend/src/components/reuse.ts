import type { Schemas } from "../api/client";

/** Navigation state that tells the run page which scenario version was asked for (#118). */
export interface ReuseState {
  reusedForVersion: number;
}

/** State for opening a run just started: set when a run of another version was reused. */
export function reuseState(
  run: Pick<Schemas["RunOut"], "reused_for_version">,
): ReuseState | undefined {
  return run.reused_for_version == null ? undefined : { reusedForVersion: run.reused_for_version };
}
