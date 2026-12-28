import type { Schemas } from "../api/client";
import { intervalWidth } from "../map/styles";
import { num } from "./labels";

type Row = Schemas["ResultRow"];

/** Spatial units with the widest and the narrowest range, for the words of the uncertainty map. */
export interface WidestRanges {
  widest: Row[];
  narrowest: Row[];
}

/**
 * The spatial units whose range is the widest and the narrowest, as shown (two decimals): units
 * that read the same are named together. `null` when no range has a width, or when all read the
 * same, so no spatial unit stands out.
 */
export function widestRanges(rows: readonly Row[], lang: string): WidestRanges | null {
  const wide = rows
    .flatMap((row) => {
      const width = intervalWidth(row.low, row.high);
      return width === null ? [] : [{ row, width, shown: num(width, lang) }];
    })
    .sort((a, b) => b.width - a.width);
  const first = wide[0];
  const last = wide[wide.length - 1];
  if (!first || !last || first.shown === last.shown) return null;
  return {
    widest: wide.filter((w) => w.shown === first.shown).map((w) => w.row),
    narrowest: wide.filter((w) => w.shown === last.shown).map((w) => w.row),
  };
}
