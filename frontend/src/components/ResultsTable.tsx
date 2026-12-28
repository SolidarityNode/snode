import type { RefObject } from "react";

import type { Schemas } from "../api/client";
import { useT } from "../i18n/context";
import { scaleColour, type ColourScale } from "../map/styles";
import { ColourMark } from "./ColourMark";
import { IntervalValue } from "./IntervalValue";
import { changeText, label, phraseText } from "./labels";
import { ResultWords, type WordsItem } from "./ResultWords";
import type { Selection } from "./selection";
import type { useSelectedUnit } from "./useSelectedUnit";

type Row = Schemas["ResultRow"];
type RowProps = ReturnType<typeof useSelectedUnit>["rowProps"];

/**
 * The values of one group, service and indicator per spatial unit, with their ranges, the value
 * without the scenario and the difference. Shared by the page of a run and the preview in the
 * scenario editor (#157). Display only.
 */
export function ResultsTable({
  rows,
  selection,
  groupName,
  serviceName,
  unitType,
  unit,
  interval,
  better,
  quality,
  scale,
  closed,
  withScenario,
  wordsOf,
  tableRef,
  rowProps,
}: {
  rows: Row[];
  selection: Selection;
  groupName: string;
  serviceName: string;
  /** What the spatial units are, for example `postal_code`. */
  unitType: string;
  unit: string;
  interval: string;
  better: "lower" | "higher" | null | undefined;
  /** Data quality per spatial unit. */
  quality: ReadonlyMap<string, string>;
  scale: ColourScale;
  /** Roads the scenario closes. */
  closed: ReadonlySet<string>;
  /** Show the columns without the scenario and the difference (not for the current situation). */
  withScenario: boolean;
  /** A row's value in words. */
  wordsOf: (row: Row) => WordsItem | null;
  tableRef: RefObject<HTMLTableElement | null>;
  rowProps: RowProps;
}) {
  const { t } = useT();
  return (
    <div className="table-scroll" tabIndex={0}>
      <table data-testid="results-table" ref={tableRef}>
        <caption>
          {t("results.table_caption", {
            indicator: label(t, "indicator", selection.indicator),
            group: groupName,
            service: serviceName,
            unit_plural: label(t, "unit_type", `${unitType}_plural`),
          })}
        </caption>
        <thead>
          <tr>
            <th scope="col">{label(t, "unit_type", unitType)}</th>
            {withScenario ? (
              <>
                <th scope="col">{t("results.value")}</th>
                <th scope="col">{t("results.before")}</th>
                <th scope="col">{t("results.changed")}</th>
              </>
            ) : (
              // The current situation has no scenario to compare with (#72).
              <th scope="col">{t("results.value_current")}</th>
            )}
            <th scope="col">{t("results.warnings")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <ResultTableRow
              key={r.unit_id}
              row={r}
              rowProps={rowProps(r.unit_id)}
              words={wordsOf(r)}
              quality={quality.get(r.unit_id) ?? ""}
              unit={unit}
              interval={interval}
              better={better}
              indicator={selection.indicator}
              service={serviceName}
              colour={scaleColour(scale, r.median)}
              closedNote={[...closed].sort().join(", ")}
              withScenario={withScenario}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** One row of the results table (#162): name and code, with and without the scenario, the
 * difference in words, and notes (edge effect, data quality) with their explanations. */
function ResultTableRow({
  row: r,
  rowProps,
  words,
  quality: q,
  unit,
  interval,
  better,
  indicator,
  service,
  colour,
  closedNote,
  withScenario,
}: {
  row: Row;
  /** What makes the row selectable (`useSelectedUnit`). */
  rowProps: ReturnType<RowProps>;
  /** The value in words, first in the notes (#267). */
  words: WordsItem | null;
  quality: string;
  unit: string;
  interval: string;
  better: "lower" | "higher" | null | undefined;
  indicator: string;
  service: string;
  /** The unit's colour on the map. */
  colour: string;
  /** Roads the scenario closes, named in the notes of a unit that needs more time (#252). */
  closedNote: string;
  /** Show the columns without the scenario and the difference (not for the current situation). */
  withScenario: boolean;
}) {
  const { t, lang } = useT();
  const diff = changeText(t, lang, r, unit, better);
  // Without a most likely change the difference itself says in how many draws it changes (#43).
  const phrase = r.difference ? phraseText(t, lang, indicator, r.difference, unit, service) : null;
  const { changed } = r;
  const lowQuality = ["estimated", "open_data"].includes(q);
  return (
    <tr {...rowProps}>
      <th scope="row">
        {r.unit_name} <span className="muted">{t("results.code", { code: r.unit_id })}</span>
      </th>
      <td>
        {changed ? (
          <strong data-testid="scenario-value">
            <ColourMark colour={colour} />
            <IntervalValue
              value={r.median}
              low={r.low}
              high={r.high}
              unit={unit}
              interval={interval}
            />
          </strong>
        ) : (
          <IntervalValue
            value={r.median}
            low={r.low}
            high={r.high}
            unit={unit}
            interval={interval}
          />
        )}
      </td>
      {withScenario && (
        <>
          <td>
            {r.baseline === null ? (
              "—"
            ) : (
              <IntervalValue
                value={r.baseline}
                low={r.baseline_low}
                high={r.baseline_high}
                unit={unit}
                interval={interval}
              />
            )}
          </td>
          <td>
            {changed ? <strong data-testid="changed">{diff}</strong> : diff}
            {changed && phrase && (
              <>
                <br />
                <small className="muted" data-testid="phrase">
                  {phrase}
                </small>
              </>
            )}
          </td>
        </>
      )}
      <td>
        {words && <ResultWords items={[words]} />}
        {closedNote && indicator.startsWith("travel_time") && (r.difference ?? 0) > 1e-9 && (
          <p className="note" data-testid="closed-note">
            {t("results.note_closed_road", { unit: r.unit_name, roads: closedNote })}
          </p>
        )}
        {r.edge_effect_warning && (
          <span title={t("results.edge_effect_tooltip")}>
            ⚠ {t("results.edge_effect")}
            <span className="sr-only"> {t("results.edge_effect_tooltip")}</span>
          </span>
        )}
        {r.edge_effect_warning && lowQuality && " · "}
        {lowQuality && (
          <span
            className="badge"
            title={t("results.quality_tooltip", { quality: label(t, "quality", q) })}
          >
            {label(t, "quality", q)}
          </span>
        )}
      </td>
    </tr>
  );
}
