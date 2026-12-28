import en from "../i18n/en.json";
import type { MessageKey, Translate } from "../i18n/context";
import { num } from "./labels";
import { ALL_RESIDENTS } from "./selection";

/** Whom and what a page's results are about, by name: the words of every row's sentence. */
export interface MeaningContext {
  indicator: string;
  /** Group id (`ALL` for all residents) and name. */
  group: string;
  groupName: string;
  serviceName: string;
  serviceUnit: string | null | undefined;
  /** Who makes the trip; `unknown` when the run does not say. */
  travels: "clients" | "staff" | "unknown";
  /** Whose values: one spatial unit (by default), or the whole municipality (its totals, #83). */
  area?: "municipality";
}

/** A value in words: its sentence, and what its unit of measure is (none for shares and zero). */
export interface Meaning {
  text: string;
  unitNote: string | null;
}

/**
 * Who travels for a service, read from the run's own indicators: a staff-travel service has the
 * demand coverage of the staff, any other one those on foot and by car (Spec 01 R12, R14).
 */
export function whoTravels(
  rows: readonly { service_id: string; indicator: string }[],
  service: string,
): MeaningContext["travels"] {
  const has = (indicator: string) =>
    rows.some((r) => r.service_id === service && r.indicator === indicator);
  if (has("accessibility_staff")) return "staff";
  return has("accessibility_walk") ? "clients" : "unknown";
}

/**
 * What a value means for the people concerned (#267, docs/i18n/phrasebook.md), for example "In a
 * typical week, about 4 appointments … are not covered by the facilities they can reach". The
 * number is rounded; the value with its range always stands next to the sentence. `null` without
 * a value, or for an indicator without a sentence (the diagnostic ones).
 */
export function meaningOf(
  t: Translate,
  lang: string,
  context: MeaningContext,
  unitName: string,
  value: number | null | undefined,
): Meaning | null {
  if (value === null || value === undefined) return null;
  const { indicator, group, groupName, serviceName: service, serviceUnit, travels } = context;
  const lens = group === ALL_RESIDENTS ? "all" : "group";
  const people = context.area ? (`${context.area}_${lens}` as const) : lens;
  const names = { unit: unitName, group: groupName };
  const words = {
    service,
    // The same people as subject and as object: Greek has two forms.
    who: t(`meaning.who.${people}`, names),
    whom: t(`meaning.whom.${people}`, names),
    reach: t(`meaning.reach.${travels}`),
  };
  const share = `meaning.${indicator}`;
  if (share in en) {
    return { text: t(share as MessageKey, { ...words, amount: num(value, lang) }), unitNote: null };
  }
  const unitNote = `meaning.${context.area ? `unit_${context.area}` : "unit"}.${serviceUnit ?? ""}`;
  if (!(`${share}.zero` in en) || !(unitNote in en)) return null;
  // Below 0.005 the value itself is shown as 0 (`num`).
  if (value < 0.005) return { text: t(`${share}.zero` as MessageKey, words), unitNote: null };
  const n = Math.round(value);
  const form = n > 1 ? "other" : "one";
  const amount = t(`meaning.amount.${serviceUnit ?? ""}.${n === 0 ? "less" : form}` as MessageKey, {
    n: num(n, lang),
  });
  return {
    text: t(`${share}.${form}` as MessageKey, { ...words, amount }),
    unitNote: t(unitNote as MessageKey),
  };
}
