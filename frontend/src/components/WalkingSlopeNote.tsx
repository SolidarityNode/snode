import { useT } from "../i18n/context";
import type { Diagnostics } from "./diagnostics";

/**
 * How walking times count the slope (Spec 01 R13; OQ-36): the slope function, the roads without a
 * slope that count as flat, or that all of them do. Nothing for a run before slope was recorded.
 */
export function WalkingSlopeNote({ diagnostics }: { diagnostics: Diagnostics }) {
  const { t } = useT();
  const record = diagnostics?.walking_slope as
    { walking_edges: number; without_slope: number } | undefined;
  if (!record) return null;
  const { walking_edges: total, without_slope: count } = record;
  return (
    <p className="muted" role="note" data-testid="walking-slope">
      {count === total ? t("results.slope_flat") : t("results.slope")}
      {count > 0 && count < total && ` ${t("results.slope_missing", { count, total })}`}
    </p>
  );
}
