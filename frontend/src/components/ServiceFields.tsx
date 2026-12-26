import { useT } from "../i18n/context";
import { label } from "./labels";
import { LEVELS, type Field } from "./serviceInputs";

const NUMBERS: readonly Field[] = [
  "places",
  "staff",
  "staff_hours_week",
  "declared_max_week",
  "throughput",
];
const FIELDS: readonly Field[] = [
  "service_id",
  "places",
  "places_source",
  "staff",
  "staff_hours_week",
  "staff_source",
  "opening_hours",
  "hours_source",
  "declared_max_week",
  "declared_source",
  "throughput",
  "throughput_unit",
];

/**
 * The capacity inputs of one service in the edit forms of the hub and of a municipal
 * installation: the columns of the import template, each value with its source level.
 */
export function ServiceFields({
  values,
  required = false,
  onChange,
}: {
  values: Record<string, string>;
  required?: boolean;
  onChange: (values: Record<string, string>) => void;
}) {
  const { t } = useT();
  return FIELDS.map((k) => (
    <label key={k}>
      {label(t, "hub.field", k)}{" "}
      {k.endsWith("_source") ? (
        <select
          value={values[k] ?? ""}
          onChange={(e) => {
            onChange({ ...values, [k]: e.target.value });
          }}
        >
          <option value="">—</option>
          {LEVELS.map((l) => (
            <option key={l} value={l}>
              {t(`source.${l}`)}
            </option>
          ))}
        </select>
      ) : (
        <input
          {...(NUMBERS.includes(k) ? { type: "number", min: 0, step: "any" } : {})}
          value={values[k] ?? ""}
          required={required && k === "service_id"}
          onChange={(e) => {
            onChange({ ...values, [k]: e.target.value });
          }}
        />
      )}
    </label>
  ));
}
