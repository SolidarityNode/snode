import { useEffect, useState } from "react";

import { api, unwrap } from "../api/client";
import type { EffectShareRow, ExplanationRow, StatementRow, WhatIfRow } from "./causes";

/** The tables read here, with the rows the model writes. */
interface Tables {
  gap_explanations: ExplanationRow;
  gap_statements: StatementRow;
  gap_what_if: WhatIfRow;
  effect_shares: EffectShareRow;
}

/**
 * A model table of a run, as stored. `rows` is `null` while it loads and empty when the run has no
 * such table (the diagnostic model, or a run made before the table existed).
 */
export function useRunTable<Name extends keyof Tables>(
  runId: string,
  name: Name,
): { rows: Tables[Name][] | null; error: unknown } {
  const [rows, setRows] = useState<Tables[Name][] | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let current = true;
    unwrap(api.GET("/runs/{run_id}/tables/{name}", { params: { path: { run_id: runId, name } } }))
      .then((r) => {
        if (current) setRows(r as unknown as Tables[Name][]);
      })
      .catch((e: unknown) => {
        if (current) setError(e);
      });
    return () => {
      current = false;
    };
  }, [runId, name]);

  return { rows, error };
}
