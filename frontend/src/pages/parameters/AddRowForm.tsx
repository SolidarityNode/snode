import type { FeatureCollection } from "geojson";
import { useEffect, useState } from "react";

import { getLayer, type Schemas } from "../../api/client";
import { ErrorMessage } from "../../components/ErrorMessage";
import { label } from "../../components/labels";
import { useT } from "../../i18n/context";
import { OverrideForm } from "./OverrideForm";
import {
  KEY_COLUMNS,
  KEY_VALUES,
  keyWord,
  sameKey,
  type Cells,
  type State,
  type ValueRow,
} from "./words";

type Option = [value: string, text: string];

function property(feature: FeatureCollection["features"][number], name: string): string {
  const value: unknown = feature.properties?.[name];
  return typeof value === "string" ? value : "";
}

/**
 * Add a row with a key the parameter set does not have (ADR 0021, "adds a more specific one"):
 * the parameter is fixed, the person chooses what the value is only for, among the key columns
 * the API says the parameter takes, and then gives the value as for any other row.
 */
export function AddRowForm({
  from,
  state,
  catalog,
  onCancel,
  onSave,
}: {
  from: ValueRow;
  state: State;
  catalog: Schemas["CatalogOut"];
  onCancel: () => void;
  onSave: (row: Cells, fromOperation: boolean) => Promise<string[]>;
}) {
  const { t } = useT();
  const info = state.parameters.find((p) => p.code === from.parameter);
  const required = info?.required ?? [];
  const columns = KEY_COLUMNS.filter((c) => required.includes(c) || info?.optional.includes(c));
  const [key, setKey] = useState<Cells>(from.key);
  const [units, setUnits] = useState<FeatureCollection | null>(null);
  const [facilities, setFacilities] = useState<FeatureCollection | null>(null);
  const [error, setError] = useState<unknown>(null);

  const needsUnits = columns.includes("area_id");
  const needsFacilities = columns.includes("facility_id");
  useEffect(() => {
    if (needsUnits) getLayer(state.data_version_id, "spatial_units").then(setUnits).catch(setError);
    if (needsFacilities)
      getLayer(state.data_version_id, "facilities").then(setFacilities).catch(setError);
  }, [needsUnits, needsFacilities, state.data_version_id]);

  const named = (features: FeatureCollection | null, id: string): Option[] =>
    (features?.features ?? []).map((f) => [
      property(f, id),
      property(f, "name") || property(f, id),
    ]);
  function options(column: string): Option[] {
    if (column === "group_id")
      return [
        [
          "ALL",
          required.includes(column) ? t("results.all_residents") : t("params.only_all_residents"),
        ],
        ...catalog.groups.map((g): Option => [g.group_id, g.name]),
      ];
    if (column === "service_id") return catalog.services.map((s) => [s.service_id, s.name]);
    if (column === "facility_id") return named(facilities, "facility_id");
    if (column === "area_id") {
      const municipalities = new Set(
        (units?.features ?? []).map((f) => property(f, "municipality_id")).filter(Boolean),
      );
      return [
        ...[...municipalities]
          .sort()
          .map((m): Option => [m, t("params.municipality", { municipality: m })]),
        ...named(units, "unit_id"),
      ];
    }
    return (KEY_VALUES[column] ?? []).map((v) => [v, keyWord(t, catalog, column, v)]);
  }
  const choices = columns.map((column) => ({
    column,
    options: options(column),
    // A required column always names something; an optional one may be left open.
    any: required.includes(column) ? null : label(t, "params.any", column),
  }));

  const cells: Cells = { ...key, parameter: from.parameter };
  const exists = state.values.some((r) => sameKey(cells, { ...r.key, parameter: r.parameter }));
  const appliesTo = choices
    .map(({ column, options: list, any }) => {
      const value = key[column] ?? "";
      return value ? (list.find(([v]) => v === value)?.[1] ?? value) : any;
    })
    .join(" · ");

  return (
    <OverrideForm
      localOnly={from.local_only}
      cells={cells}
      info={info}
      title={t("params.add_title", { what: label(t, "parameter", from.parameter) })}
      blocked={exists}
      scope={
        <>
          {error !== null && <ErrorMessage error={error} />}
          <fieldset>
            <legend>{t("params.only_for")}</legend>
            {choices.map(({ column, options: list, any }) => (
              <label key={column}>
                {label(t, "params.column", column)}{" "}
                <select
                  value={key[column] ?? ""}
                  onChange={(e) => {
                    setKey((k) => ({ ...k, [column]: e.target.value }));
                  }}
                >
                  {any !== null && <option value="">{any}</option>}
                  {list.map(([value, text]) => (
                    <option key={value} value={value}>
                      {text}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </fieldset>
          <div data-testid="params-scope" aria-live="polite">
            {exists ? (
              <p>{t("params.exists")}</p>
            ) : (
              <p>
                {t("params.will_apply", { what: appliesTo })} {t("params.precedence")}
              </p>
            )}
          </div>
        </>
      }
      onCancel={onCancel}
      onSave={onSave}
    />
  );
}
