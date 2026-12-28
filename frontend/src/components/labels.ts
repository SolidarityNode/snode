import en from "../i18n/en.json";
import type { Schemas } from "../api/client";
import type { MessageKey, Translate } from "../i18n/context";
import { drawShare } from "../map/coverage";

/** Translate a dynamic value (status, role, indicator id …) with a prefix; fall back to the id. */
export function label(t: Translate, prefix: string, id: string | null | undefined): string {
  if (id === null || id === undefined) return "—";
  const key = `${prefix}.${id}`;
  return key in en ? t(key as MessageKey) : id;
}

/** Format a number for display (locale-aware, at most two decimals). */
export function num(value: number | null | undefined, lang: string): string {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString(lang === "el" ? "el-GR" : "en-GB", { maximumFractionDigits: 2 });
}

/** Whether an indicator is a probability (unit `probability`): shown on a fixed 0–1 scale. */
export function isProbability(indicator: { unit: string } | null | undefined): boolean {
  return indicator?.unit === "probability";
}

/**
 * The unit of an indicator as shown for one service (docs/i18n/phrasebook.md, rule 1): Paper 1
 * quantities in "service units per week" read in the service's own unit ("hours per week",
 * «ραντεβού την εβδομάδα»).
 */
export function displayUnit(unit: string, serviceUnit: string | null | undefined): string {
  if (unit !== "service units per week") return unit;
  const specific = `per_week_${serviceUnit ?? ""}`;
  return `measure.${specific}` in en ? specific : "per_week";
}

/** The unit in a legend title: the unit in words, or what a share is (#72). */
export function legendUnit(t: Translate, unit: string): string {
  if (unit === "share") return t("legend.unit_share");
  if (unit === "coverage") return t("legend.unit_coverage");
  return measure(t, unit) || unit;
}

/** The unit of measure of an indicator in words ("min" → "min" / «λεπτά»); empty for shares. */
export function measure(t: Translate, unit: string): string {
  if (!unit || ["1", "probability", "count", "share", "coverage"].includes(unit)) return "";
  return label(t, "measure", unit);
}

/**
 * A value as people read it (#162): `66 min` when the indicator has no uncertainty, and
 * `18 min (most likely 15–22)` when it has; never a bare median without its range.
 */
export function intervalText(
  t: Translate,
  lang: string,
  value: number | null | undefined,
  low: number | null | undefined,
  high: number | null | undefined,
  unit = "",
): string {
  if (value === null || value === undefined) return t("result.not_available");
  const words = measure(t, unit);
  const shown = words ? `${num(value, lang)} ${words}` : num(value, lang);
  if (low === high && low === value) return shown;
  return t("result.likely_range", { value: shown, low: num(low, lang), high: num(high, lang) });
}

/**
 * A difference with its sign and, when the indicator says which way is better, whether it is
 * better or worse: `+36 min (worse)`; `no change` for zero; `—` when there is none.
 */
export function differenceText(
  t: Translate,
  lang: string,
  difference: number | null | undefined,
  unit: string,
  better: "lower" | "higher" | null | undefined,
): string {
  if (difference === null || difference === undefined) return "—";
  if (Math.abs(difference) < 1e-9) return t("result.no_change");
  const words = measure(t, unit);
  const sign = difference > 0 ? "+" : "−";
  const amount = `${sign}${num(Math.abs(difference), lang)}${words ? ` ${words}` : ""}`;
  if (!better) return amount;
  const improves = better === "lower" ? difference < 0 : difference > 0;
  return t(improves ? "result.better" : "result.worse", { amount });
}

/** A signed number with at most two decimals: "+0.9", "−0.7" or "0". */
export function signed(value: number, lang: string): string {
  const amount = num(Math.abs(value), lang);
  if (amount === "0") return amount;
  return `${value > 0 ? "+" : "−"}${amount}`;
}

/** A difference as the API gives it (ADR 0017, "Differences"; #43). */
export type Difference = Pick<
  Schemas["ResultRow"],
  | "difference"
  | "difference_low"
  | "difference_high"
  | "difference_kind"
  | "changed_share"
  | "changed"
>;

/**
 * What a scenario, or run A against run B, changes: a difference taken draw by draw with its range,
 * `+6.52 hours per week (most likely between +0.54 and +11.07) (worse)`; when its most likely
 * value is 0 but it changes, also in how many draws. Any other difference as {@link differenceText}.
 */
export function changeText(
  t: Translate,
  lang: string,
  d: Difference,
  unit: string,
  better: "lower" | "higher" | null | undefined,
): string {
  const { difference: value, difference_low: low, difference_high: high } = d;
  if (d.difference_kind !== "draws" || value == null || low == null || high == null) {
    return differenceText(t, lang, value, unit, better);
  }
  if (!d.changed) return t("result.no_change_range");
  const words = measure(t, unit);
  const text = t("result.likely_between", {
    value: `${signed(value, lang)}${words ? ` ${words}` : ""}`,
    low: signed(low, lang),
    high: signed(high, lang),
  });
  if (value === 0) {
    return `${text}, ${t("result.changes_in", { share: drawShare(d.changed_share, lang) })}`;
  }
  if (!better) return text;
  const improves = better === "lower" ? value < 0 : value > 0;
  return t(improves ? "result.better" : "result.worse", { amount: text });
}

/**
 * Name of a run's interval from its quantile levels (ADR 0017): `[0.05, 0.95]` → "90 % interval",
 * asymmetric levels → "10–95 % quantile interval", missing levels → a generic name.
 */
export function intervalLabel(
  t: Translate,
  lang: string,
  levels: readonly number[] | null | undefined,
): string {
  const [low, high] = levels ?? [];
  if (levels?.length !== 2 || low === undefined || high === undefined) {
    return t("result.interval_unknown");
  }
  if (Math.abs(low + high - 1) < 1e-9) {
    return t("result.interval_central", { p: num((high - low) * 100, lang) });
  }
  return t("result.interval_quantiles", { low: num(low * 100, lang), high: num(high * 100, lang) });
}

/**
 * What a difference means for the people concerned, in words (#162, docs/i18n/phrasebook.md):
 * the indicator's own phrase for an increase, a decrease or no change, for example "on foot,
 * people need 36 min more to reach the nearest facility offering Home care". `null` when the
 * indicator has no phrases or there is no difference.
 */
export function phraseText(
  t: Translate,
  lang: string,
  indicator: string,
  difference: number | null | undefined,
  unit: string,
  service: string,
): string | null {
  if (difference === null || difference === undefined) return null;
  // (A value that changes only in some draws has a difference of 0: its text says so, not this.)
  const direction = Math.abs(difference) < 1e-9 ? "same" : difference > 0 ? "increase" : "decrease";
  const key = `phrase.${indicator}.${direction}`;
  if (!(key in en)) return null;
  const words = measure(t, unit);
  const amount = `${num(Math.abs(difference), lang)}${words ? ` ${words}` : ""}`;
  return t(key as MessageKey, { amount, service });
}

/**
 * The sentence above a value map that says how to read its colours (#252, docs/i18n/phrasebook.md):
 * what the colour shows and which way is better. Each indicator has its own (`read.<indicator>`,
 * with the service by name); an indicator without one gets the general sentence for its direction.
 */
export function readText(
  t: Translate,
  indicator: string,
  better: "lower" | "higher" | null | undefined,
  service: string,
): string {
  const key = `read.${indicator}`;
  if (key in en) return t(key as MessageKey, { service });
  const general = `read.generic.${better ?? "none"}`;
  return t(general as MessageKey);
}

/**
 * The two ends of a value scale in words, with "(better)" or "(worse)" where the indicator has a
 * direction: `{ low: "shorter time (better)", high: "longer time (worse)" }`.
 */
export function scaleEnds(
  t: Translate,
  indicator: string,
  better: "lower" | "higher" | null | undefined,
): { low: string; high: string; lowWords: string; highWords: string } {
  const own = `scale.${indicator}.low` in en;
  const lowWords = t((own ? `scale.${indicator}.low` : "scale.generic.low") as MessageKey);
  const highWords = t((own ? `scale.${indicator}.high` : "scale.generic.high") as MessageKey);
  const qualify = (words: string, good: boolean) =>
    t(good ? "legend.end_better" : "legend.end_worse", { words });
  if (better === "lower") {
    return { low: qualify(lowWords, true), high: qualify(highWords, false), lowWords, highWords };
  }
  if (better === "higher") {
    return { low: qualify(lowWords, false), high: qualify(highWords, true), lowWords, highWords };
  }
  return { low: lowWords, high: highWords, lowWords, highWords };
}
