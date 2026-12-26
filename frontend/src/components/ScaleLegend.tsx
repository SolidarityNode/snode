import { useT } from "../i18n/context";
import {
  CLOSED_STYLE,
  NETWORK_COLOUR,
  ORIGIN_COLOUR,
  ROUTE_CASING,
  ROUTE_STYLE,
  SUGGESTED_COLOUR,
} from "../map/contextLayers";
import { COLOURS, NOT_REPORTED, scaleClasses, type ColourScale } from "../map/styles";
import { num } from "./labels";
import { Legend } from "./Legend";

interface Props {
  title: string;
  scale: ColourScale;
  /** Add "not reported" and edge-effect entries (results maps). */
  unitMarks?: boolean;
  /** Data-quality entries, shown only while the quality layer is on. */
  quality?: boolean;
  testId?: string;
  /** The sentence that says how to read the colours (value maps). */
  read?: string | undefined;
  /** The two ends of the scale in words, shown on the first and the last class. */
  ends?: { low: string; high: string } | undefined;
  /** Entries for the road network and the facilities of the service (shown with them). */
  context?: boolean;
  /** Add the entry for roads closed by the scenario (when the map shows some). */
  closedRoads?: boolean;
  /** Add the entry for the outline of the selected spatial unit (#267). */
  selected?: boolean;
  /** Entries for the selected unit's quickest route and nearest facility (#254). */
  route?: boolean;
}

/** Legend of a classed colour scale, with every class in words. */
export function ScaleLegend({
  title,
  scale,
  unitMarks = true,
  quality = false,
  testId,
  read,
  ends,
  context = false,
  closedRoads = false,
  selected = false,
  route = false,
}: Props) {
  const { t, lang } = useT();
  const { breaks } = scale;
  const count = scaleClasses(scale);
  const classes = scale.colours.slice(0, count).map((colour, i) => {
    const range =
      breaks.length === 0
        ? t("legend.no_values")
        : i === 0
          ? `≤ ${num(breaks[0], lang)}`
          : i >= breaks.length
            ? `> ${num(breaks[breaks.length - 1], lang)}`
            : `${num(breaks[i - 1], lang)} – ${num(breaks[i], lang)}`;
    // The ends say in words what the numbers mean (#252).
    const words = count > 1 && i === 0 ? ends?.low : count > 1 && i === count - 1 ? ends?.high : "";
    return { colour, label: words ? `${range}: ${words}` : range };
  });
  return (
    <div data-testid={testId}>
      {read && <p className="legend__read">{read}</p>}
      <Legend
        title={title}
        items={[
          ...classes,
          ...(unitMarks
            ? [
                { colour: NOT_REPORTED, dashed: true, label: t("legend.not_reported") },
                { colour: "#ffffff", outline: COLOURS.purple, label: t("legend.edge_effect") },
              ]
            : []),
          ...(context
            ? [
                { colour: NETWORK_COLOUR, shape: "line" as const, label: t("legend.network") },
                ...(closedRoads
                  ? [
                      {
                        colour: CLOSED_STYLE.color,
                        shape: "line" as const,
                        dashed: true,
                        label: t("legend.closed_road"),
                      },
                    ]
                  : []),
                {
                  colour: COLOURS.blue,
                  outline: COLOURS.blue,
                  shape: "dot" as const,
                  label: t("legend.service_facility"),
                },
                {
                  colour: ORIGIN_COLOUR,
                  outline: ORIGIN_COLOUR,
                  shape: "dot" as const,
                  label: t("legend.origin"),
                },
              ]
            : []),
          ...(selected
            ? [{ colour: "#ffffff", outline: COLOURS.dark, label: t("legend.route_unit") }]
            : []),
          ...(route
            ? [
                {
                  colour: ROUTE_STYLE.color,
                  casing: ROUTE_CASING.color,
                  shape: "line" as const,
                  label: t("legend.route_line"),
                },
                {
                  colour: SUGGESTED_COLOUR,
                  outline: COLOURS.dark,
                  shape: "dot" as const,
                  label: t("legend.route_facility"),
                },
              ]
            : []),
          ...(quality
            ? [
                { pattern: "hatch" as const, label: t("legend.estimated") },
                { pattern: "dots" as const, label: t("legend.open_data") },
              ]
            : []),
        ]}
      />
    </div>
  );
}
