import { useT } from "../i18n/context";
import { ROUTE_STYLE, SUGGESTED_COLOUR } from "../map/contextLayers";
import { COLOURS } from "../map/styles";
import { Legend } from "./Legend";
import { label } from "./labels";
import type { Mode } from "./routes";

/**
 * Under the maps: choose a unit (as clicking it on a map does), the legend of the route and the
 * sentence that says it in words (#254). Display only.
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
          <Legend
            title={t("legend.route_title")}
            items={[
              { colour: "#ffffff", outline: COLOURS.dark, label: t("legend.route_unit") },
              { colour: ROUTE_STYLE.color, shape: "line", label: t("legend.route_line") },
              {
                colour: SUGGESTED_COLOUR,
                outline: COLOURS.dark,
                shape: "dot",
                label: t("legend.route_facility"),
              },
            ]}
          />
        </>
      )}
    </div>
  );
}
