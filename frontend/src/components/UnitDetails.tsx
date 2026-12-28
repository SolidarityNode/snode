import type { Schemas } from "../api/client";
import { useT } from "../i18n/context";
import { GapExplanation } from "./GapExplanation";
import { changeText, displayUnit, intervalText, label } from "./labels";
import { whoTravels } from "./meaning";

type Row = Schemas["ResultRow"];

/** The Paper 1 values shown for one unit, in reading order (Spec 01 R21, R22; §15.2–15.4). */
const SHOWN = [
  "estimated_demand",
  "supply",
  "service_gap",
  "service_gap_ratio",
  "service_gap_car",
  "service_gap_no_car",
] as const;

/**
 * Details of one spatial unit for the chosen group and service (#73): estimated demand, supply,
 * the service gap and its ratio, and the gap of residents with and without a car (R22), each with
 * its range, and why the service gap is high (#90). All of it comes from the run; this panel only
 * shows it.
 */
export function UnitDetails({
  runId,
  rows,
  units,
  unit,
  onChange,
  group,
  service,
  indicators,
  serviceUnit,
  groupName,
  serviceName,
  withScenario = false,
}: {
  runId: string;
  rows: Row[];
  units: { id: string; name: string }[];
  unit: string;
  onChange: (unit: string) => void;
  group: string;
  service: string;
  indicators: Schemas["IndicatorOut"][];
  serviceUnit: string | null | undefined;
  groupName: string;
  serviceName: string;
  /** Show each value also without the scenario, with the difference (#43). */
  withScenario?: boolean;
}) {
  const { t, lang } = useT();
  const unitOf = new Map(indicators.map((i) => [i.id, i.unit]));
  const betterOf = new Map(indicators.map((i) => [i.id, i.better]));
  const values = new Map(
    rows
      .filter((r) => r.unit_id === unit && r.group_id === group && r.service_id === service)
      .map((r) => [r.indicator, r]),
  );
  const measured = (id: string) => displayUnit(unitOf.get(id) ?? "", serviceUnit);
  const text = (id: string) => {
    const r = values.get(id);
    return r
      ? intervalText(t, lang, r.median, r.low, r.high, measured(id))
      : t("result.not_available");
  };
  const effect = (id: string) => {
    const r = values.get(id);
    if (!r || r.baseline === null) return ["—", "—"];
    return [
      intervalText(t, lang, r.baseline, r.baseline_low, r.baseline_high, measured(id)),
      changeText(t, lang, r, measured(id), betterOf.get(id)),
    ];
  };
  return (
    <div className="panel" data-testid="unit-details">
      <h3>{t("details.title")}</h3>
      <label>
        {t("details.choose")}{" "}
        <select
          value={unit}
          onChange={(e) => {
            onChange(e.target.value);
          }}
        >
          <option value="">{t("details.none")}</option>
          {units.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </select>
      </label>
      {unit === "" ? (
        <p className="muted">{t("details.hint")}</p>
      ) : (
        <>
          <p className="muted">{t("details.lens", { group: groupName, service: serviceName })}</p>
          <div className="table-scroll" tabIndex={0}>
            <table data-testid="unit-details-table">
              {withScenario && (
                <thead>
                  <tr>
                    <th scope="col">{t("results.indicator")}</th>
                    <th scope="col">{t("results.value")}</th>
                    <th scope="col">{t("results.before")}</th>
                    <th scope="col">{t("results.changed")}</th>
                  </tr>
                </thead>
              )}
              <tbody>
                {SHOWN.filter((id) => unitOf.has(id)).map((id) => (
                  <tr key={id}>
                    <th scope="row">{label(t, "indicator", id)}</th>
                    <td>{text(id)}</td>
                    {withScenario && effect(id).map((cell, i) => <td key={i}>{cell}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">{t("details.classes_note")}</p>
          <GapExplanation
            runId={runId}
            unit={unit}
            group={group}
            service={service}
            supply={text("supply")}
            staffTravel={whoTravels(rows, service) === "staff"}
            withScenario={withScenario}
          />
        </>
      )}
    </div>
  );
}
