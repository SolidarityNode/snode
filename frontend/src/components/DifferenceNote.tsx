import { useT } from "../i18n/context";
import type { Difference } from "./labels";

/**
 * One line on how the differences of a scenario were taken (ADR 0017, "Differences"; #43): draw by
 * draw in the same run, or, in a run made before that, between two most likely values. Nothing for
 * exact values and where there is no difference.
 */
export function DifferenceNote({ rows }: { rows: readonly Difference[] }) {
  const { t } = useT();
  const kind = rows.find((r) => r.difference_kind != null)?.difference_kind;
  if (kind !== "draws" && kind !== "medians") return null;
  return (
    <p className="muted" role="note" data-testid="difference-note">
      {t(`results.difference_${kind}`)}
    </p>
  );
}
