import { useMemo } from "react";

import type { Schemas } from "../api/client";
import { valueScale, type ColourScale } from "../map/styles";
import { isProbability } from "./labels";

/** The colour scale of the values of one group, service and indicator (ADR 0026). */
export function useValueScale(
  rows: Schemas["ResultRow"][],
  indicator: Schemas["IndicatorOut"] | undefined,
): ColourScale {
  const probability = isProbability(indicator);
  const better = indicator?.better;
  return useMemo(
    () =>
      valueScale(
        rows.map((r) => r.median).filter((v): v is number => v !== null),
        probability,
        better,
      ),
    [rows, probability, better],
  );
}
