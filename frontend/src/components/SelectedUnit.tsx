import type { ReactNode } from "react";

import { useT } from "../i18n/context";
import { IntervalValue } from "./IntervalValue";

export interface SelectedValue {
  label: string;
  value: number | null | undefined;
  low: number | null | undefined;
  high: number | null | undefined;
  interval: string;
}

/**
 * The box under the maps (#267): the selected spatial unit, its value with its range (one per run
 * or situation) and, as children, what it means in words. Display only.
 */
export function SelectedUnit({
  unitName,
  lens,
  values,
  unit,
  difference,
  children,
}: {
  /** Name of the selected spatial unit, or `null` when none is selected. */
  unitName: string | null;
  /** Indicator, group and service shown. */
  lens: string;
  values: SelectedValue[];
  unit: string;
  /** What changes between the values, in words with its range (`changeText`); none by default. */
  difference?: { label: string; text: string } | null;
  children?: ReactNode;
}) {
  const { t } = useT();
  return (
    <div className="panel" data-testid="selected-unit">
      <h3>{t("selected.title")}</h3>
      <div role="status">
        {unitName === null ? (
          <p className="muted">{t("selected.hint")}</p>
        ) : (
          <>
            <p>
              <strong>{unitName}</strong> <span className="muted">{lens}</span>
            </p>
            <ul>
              {values.map((v) => (
                <li key={v.label}>
                  {v.label}:{" "}
                  <strong>
                    <IntervalValue
                      value={v.value}
                      low={v.low}
                      high={v.high}
                      unit={unit}
                      interval={v.interval}
                    />
                  </strong>
                </li>
              ))}
              {difference && (
                <li data-testid="selected-difference">
                  {difference.label}: <strong>{difference.text}</strong>
                </li>
              )}
            </ul>
            {children}
          </>
        )}
      </div>
    </div>
  );
}
