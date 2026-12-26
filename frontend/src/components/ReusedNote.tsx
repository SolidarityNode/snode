import { useLocation } from "react-router";

import { useT } from "../i18n/context";
import type { ReuseState } from "./reuse";

/**
 * Says that the run was computed for another version of the scenario with the same content and
 * reused (ADR 0017, #118). Shown only after starting a run, not when the run is opened by a link.
 */
export function ReusedNote({ version }: { version: number }) {
  const { t } = useT();
  const state = useLocation().state as Partial<ReuseState> | null;
  if (state?.reusedForVersion == null) return null;
  return (
    <p role="note" data-testid="reused-note">
      {t("run.reused", { version, requested: state.reusedForVersion })}
    </p>
  );
}
