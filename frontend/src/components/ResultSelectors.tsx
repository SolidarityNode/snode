import type { Schemas } from "../api/client";
import { useT } from "../i18n/context";
import { label } from "./labels";

import { ALL_RESIDENTS, type Selection } from "./selection";

interface Props {
  catalog: Schemas["CatalogOut"];
  indicators: Schemas["IndicatorOut"][];
  value: Selection;
  onChange: (value: Selection) => void;
  /** The run reports all residents as their own lens, listed first (Spec 01 R8, §8.4). */
  allResidents?: boolean;
  /** Groups the run could not compute for the chosen service, with the reason (ADR 0021; #73). */
  disabledGroups?: Map<string, string>;
}

/** Group, service and indicator selectors shared by the run and compare views. */
export function ResultSelectors({
  catalog,
  indicators,
  value,
  onChange,
  allResidents = false,
  disabledGroups,
}: Props) {
  const { t } = useT();
  return (
    <fieldset className="selectors">
      <legend>{t("results.selectors")}</legend>
      <label>
        {t("results.group")}
        <select
          value={value.group}
          onChange={(e) => {
            onChange({ ...value, group: e.target.value });
          }}
        >
          {allResidents && <option value={ALL_RESIDENTS}>{t("results.all_residents")}</option>}
          {catalog.groups.map((g) => {
            const reason = disabledGroups?.get(g.group_id);
            return (
              <option key={g.group_id} value={g.group_id} disabled={reason !== undefined}>
                {reason ? t("results.group_disabled", { group: g.name, reason }) : g.name}
              </option>
            );
          })}
        </select>
      </label>
      <label>
        {t("results.service")}
        <select
          value={value.service}
          onChange={(e) => {
            onChange({ ...value, service: e.target.value });
          }}
        >
          {catalog.services.map((s) => (
            <option key={s.service_id} value={s.service_id}>
              {s.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("results.indicator")}
        <select
          value={value.indicator}
          onChange={(e) => {
            onChange({ ...value, indicator: e.target.value });
          }}
        >
          {indicators.map((i) => (
            <option key={i.id} value={i.id}>
              {label(t, "indicator", i.id)}
            </option>
          ))}
        </select>
      </label>
    </fieldset>
  );
}
