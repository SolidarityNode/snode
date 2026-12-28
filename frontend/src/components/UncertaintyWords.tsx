import type { Schemas } from "../api/client";
import { useT } from "../i18n/context";
import { intervalWidth } from "../map/styles";
import { intervalText, num } from "./labels";
import { widestRanges } from "./widestRanges";

type Row = Schemas["ResultRow"];

/**
 * The uncertainty map in words (Spec 01 R31, #83): how to read it, and which spatial units have
 * the widest and the narrowest range, with their values. Also the text alternative of the map.
 */
export function UncertaintyWords({ rows, unit }: { rows: Row[]; unit: string }) {
  const { t, lang } = useT();
  const widths = rows.flatMap((r) => intervalWidth(r.low, r.high) ?? []);
  if (widths.length === 0) return <p className="muted">{t("uncertainty.no_values")}</p>;
  if (widths.every((w) => w === 0)) {
    return <p className="muted">{t("results.no_uncertainty")}</p>;
  }
  const found = widestRanges(rows, lang);
  const list = (units: Row[]) =>
    units
      .map((r) =>
        t("uncertainty.unit", {
          unit: r.unit_name,
          value: intervalText(t, lang, r.median, r.low, r.high, unit),
          width: num(intervalWidth(r.low, r.high), lang),
        }),
      )
      .join("; ");
  return (
    <div data-testid="uncertainty-words">
      <p className="note">{t("uncertainty.read")}</p>
      <p className="note">
        {found
          ? t("uncertainty.widest", {
              widest: list(found.widest),
              narrowest: list(found.narrowest),
            })
          : t("uncertainty.same", { width: num(widths[0], lang) })}
      </p>
    </div>
  );
}
