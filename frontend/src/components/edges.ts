import type { Translate } from "../i18n/context";
import { show } from "./changesetFields";
import { label } from "./labels";

/** Minutes for people: at most two decimals, with the decimal separator of the language. */
export function minutes(lang: string, value: number): string {
  return new Intl.NumberFormat(lang, { maximumFractionDigits: 2, useGrouping: false }).format(
    value,
  );
}

const TIME = /^travel_time_(\w+?)(_tf)?_min$/;

/**
 * One changed field of a network edge in words, for example "car, from N-A4 to N-A5: 10 min →
 * not passable". `before` holds the edge's two ends, so the direction is named, not "forward".
 */
export function edgeChange(
  t: Translate,
  lang: string,
  field: string,
  before: Record<string, unknown> | null,
  after: Record<string, unknown> | null,
): string {
  const time = TIME.exec(field);
  if (!time) {
    const yes = (state: Record<string, unknown> | null) =>
      state?.[field] === true ? t("common.yes") : t("common.no");
    return `${label(t, "attr", field)}: ${yes(before)} → ${yes(after)}`;
  }
  const ends = [show(before?.from_node_id), show(before?.to_node_id)];
  if (time[2]) ends.reverse();
  const value = (state: Record<string, unknown> | null) => {
    const found = state?.[field];
    return typeof found === "number"
      ? t("hub.edge.minutes", { minutes: minutes(lang, found) })
      : t("hub.edge.not_passable");
  };
  const way = t("hub.edge.way", {
    mode: label(t, "mode", time[1]),
    start: ends[0] ?? "",
    end: ends[1] ?? "",
  });
  return `${way}: ${value(before)} → ${value(after)}`;
}
