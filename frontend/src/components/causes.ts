import type { Translate } from "../i18n/context";

/** The four causes of the Paper 1 service gap, access before capacity in reach (OQ-50). */
export const CAUSES = ["demand", "access_no_car", "access_car", "capacity_in_reach"] as const;
export type Cause = (typeof CAUSES)[number];

/** The states of a cause: terciles of its draws over the area (OQ-7). */
export const CAUSE_STATES = ["low", "medium", "high"] as const;
export type CauseState = (typeof CAUSE_STATES)[number];

/** The states of the service gap (OQ-7). */
export const GAP_STATES = ["Low", "Medium", "High"] as const;
export type GapState = (typeof GAP_STATES)[number];

/** Row of the run table `gap_explanations` (Spec 01 R26, #391), as the model writes it. */
export type ExplanationRow = {
  unit_id: string;
  group_id: string;
  service_id: string;
  gap_state: GapState;
  gap_state_share: number;
  area_gap_state_share: number;
  cause: Cause;
  cause_state: CauseState;
  adverse: boolean;
  unit: number;
  unit_all: number;
  area: number;
  area_all: number;
};

/** Row of the run table `gap_statements` (OQ-50, #391). */
export type StatementRow = {
  unit_id: string;
  group_id: string;
  service_id: string;
  draws: number;
  high_draws: number;
  cause: Cause;
  adverse_share: number;
  standing_difficulty: boolean;
  separation: number | null;
  depends_on: boolean;
};

/** Row of the run table `gap_what_if` (OQ-61, #322). */
export type WhatIfRow = {
  group_id: string;
  service_id: string;
  cause: Cause;
  cause_state: CauseState;
  gap_state: GapState;
  probability_set: number | null;
  probability_as_is: number;
  left_out_share: number;
  not_accurate: boolean;
  cannot_be_set: string | null;
};

/**
 * Row of the run table `effect_shares` (ADR 0017, "Differences"; #43): the share of draws in a
 * state with and without the scenario. The difference of two shares has no range.
 */
export type EffectShareRow = {
  unit_id: string;
  group_id: string;
  service_id: string;
  /** `service_gap_state`, or an indicator of the demand coverage. */
  indicator: string;
  state: string;
  share: number;
  without: number;
  difference: number;
};

/** The name of a cause. */
export function causeName(t: Translate, cause: Cause): string {
  return t(`cause.${cause}`);
}

/** The name of a cause inside a sentence ("estimated demand"). */
export function causeInText(t: Translate, lang: string, cause: Cause): string {
  const name = causeName(t, cause);
  return name.charAt(0).toLocaleLowerCase(lang) + name.slice(1);
}

export function stateName(t: Translate, state: CauseState): string {
  return t(`cause.state.${state}`);
}
