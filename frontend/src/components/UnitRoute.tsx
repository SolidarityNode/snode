import { useT } from "../i18n/context";
import { label } from "./labels";
import type { Mode } from "./routes";

/**
 * Under the maps: choose a unit (as clicking it on a map does) and the sentence that says its
 * route in words (#254); the map legend explains the symbols. Display only.
 */
export function UnitRoutePanel({
  units,
  value,
  onChange,
  serviceName,
  mode,
  sentence,
  note,
}: {
  units: { id: string; name: string }[];
  value: string;
  onChange: (unit: string) => void;
  serviceName: string;
  mode: Mode;
  sentence: string | null;
  note: string;
}) {
  const { t } = useT();
  return (
    <div className="panel" data-testid="unit-route">
      <h3>{t("route.title")}</h3>
      <p className="muted">
        {t("route.hint", { service: serviceName, mode: label(t, "mode", mode) })}
      </p>
      <label>
        {t("route.choose")}{" "}
        <select
          value={value}
          onChange={(e) => {
            onChange(e.target.value);
          }}
        >
          <option value="">{t("route.none_option")}</option>
          {units.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name} ({u.id})
            </option>
          ))}
        </select>
      </label>
      {value && sentence && (
        <>
          <p role="status" data-testid="route-sentence">
            {sentence}
          </p>
          <p className="muted">{note}</p>
        </>
      )}
    </div>
  );
}
