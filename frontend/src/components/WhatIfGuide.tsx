import { useState } from "react";
import { Link } from "react-router";

import { useT } from "../i18n/context";
import { drawShare } from "../map/coverage";
import {
  CAUSES,
  CAUSE_STATES,
  GAP_STATES,
  causeInText,
  causeName,
  stateName,
  type Cause,
  type CauseState,
  type WhatIfRow,
} from "./causes";
import { ErrorMessage } from "./ErrorMessage";
import { useRunTable } from "./useRunTable";

/**
 * The what-if guide of the whole area (Spec 01 §4.4, R26; OQ-61, #90): the user sets one cause low,
 * medium or high and reads how likely each state of the service gap would be, next to the run as it
 * is. A guide to which scenario to try, never a result: probabilities only, no service units. The
 * answers are the rows of the run table `gap_what_if`; nothing is computed here.
 */
export function WhatIfGuide({
  runId,
  group,
  service,
  groupName,
  serviceName,
  baseline,
}: {
  runId: string;
  group: string;
  service: string;
  groupName: string;
  serviceName: string;
  /** Whether the run is of the current situation ("today") or of a scenario. */
  baseline: boolean;
}) {
  const { t } = useT();
  const { rows, error } = useRunTable(runId, "gap_what_if");
  const [cause, setCause] = useState<Cause | "">("");
  const [state, setState] = useState<CauseState | "">("");

  function content() {
    if (error) return <ErrorMessage error={error} />;
    if (!rows) return <p role="status">{t("common.loading")}</p>;
    if (rows.length === 0) return <p>{t("whatif.no_table")}</p>;
    const lens = rows.filter((r) => r.group_id === group && r.service_id === service);
    if (lens.length === 0) return <p>{t("whatif.no_demand")}</p>;

    const ofCause = lens.filter((r) => r.cause === cause);
    const cannot = ofCause.some((r) => r.cannot_be_set !== null);
    // The model says so on the rows of access with a car (R12).
    const staffTravel = lens.some((r) => r.cannot_be_set === "staff_travel");
    const seen = new Set(ofCause.map((r) => r.cause_state));
    const unseen = CAUSE_STATES.filter((s) => !seen.has(s));
    const answer = cannot ? [] : ofCause.filter((r) => r.cause_state === state);
    return (
      <>
        <p>{t("whatif.intro")}</p>
        <p className="muted">{t("details.lens", { group: groupName, service: serviceName })}</p>
        <p>
          <label>
            {t("whatif.cause")}{" "}
            <select
              value={cause}
              onChange={(e) => {
                setCause(e.target.value as Cause | "");
              }}
            >
              <option value="">{t("whatif.choose")}</option>
              {CAUSES.map((c) => (
                <option key={c} value={c}>
                  {causeName(t, c)}
                </option>
              ))}
            </select>
          </label>
        </p>
        {cause !== "" && !cannot && (
          <fieldset className="feature-list">
            <legend>{t("whatif.state")}</legend>
            {CAUSE_STATES.map((s) => (
              <label key={s}>
                <input
                  type="radio"
                  name="whatif-state"
                  value={s}
                  checked={state === s && seen.has(s)}
                  disabled={!seen.has(s)}
                  onChange={() => {
                    setState(s);
                  }}
                />
                {stateName(t, s)}
              </label>
            ))}
            {unseen.length > 0 && (
              <p className="note" data-testid="whatif-unseen">
                {t("whatif.unseen", { states: unseen.map((s) => stateName(t, s)).join(", ") })}
              </p>
            )}
          </fieldset>
        )}
        {staffTravel && cause === "access_no_car" && (
          <p className="note">{t("whatif.staff_travel_both")}</p>
        )}
        <div role="status">
          {cannot ? (
            <p data-testid="whatif-cannot">{t("whatif.staff_travel")}</p>
          ) : (
            <Answer
              key={`${group} ${service} ${cause} ${state}`}
              answer={answer}
              asIs={lens}
              baseline={baseline}
            />
          )}
        </div>
      </>
    );
  }

  return (
    <section className="panel" aria-labelledby="whatif-title" data-testid="what-if">
      <h3 id="whatif-title">{t("whatif.title")}</h3>
      {content()}
      <p role="note">
        {t("whatif.note")} <Link to="/scenarios/new">{t("whatif.open_editor")}</Link>
      </p>
    </section>
  );
}

/**
 * The probability of each state of the service gap with the cause set (`answer`), next to the run
 * as it is; only the latter while nothing is chosen. An answer the model marks as not accurate
 * (OQ-61) is in a closed section, with the share of the draws left out.
 */
function Answer({
  answer,
  asIs,
  baseline,
}: {
  answer: WhatIfRow[];
  asIs: WhatIfRow[];
  baseline: boolean;
}) {
  const { t, lang } = useT();
  const high = answer.find((r) => r.gap_state === "High");
  const probabilities = (
    <div className="table-scroll" tabIndex={0}>
      <table data-testid="whatif-table">
        <caption>{t("whatif.table")}</caption>
        <thead>
          <tr>
            <th scope="col">{t("indicator.service_gap")}</th>
            <th scope="col">{t(baseline ? "whatif.col.today" : "whatif.col.scenario")}</th>
            {high && (
              <th scope="col">
                {t("whatif.col.set", {
                  cause: causeInText(t, lang, high.cause),
                  state: stateName(t, high.cause_state),
                })}
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {GAP_STATES.map((g) => (
            <tr key={g}>
              <th scope="row">{t(`gap.state.${g}`)}</th>
              <td>
                {drawShare(asIs.find((r) => r.gap_state === g)?.probability_as_is ?? null, lang)}
              </td>
              {high && (
                <td>
                  {drawShare(answer.find((r) => r.gap_state === g)?.probability_set ?? null, lang)}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
  if (!high || high.probability_set === null) return probabilities;

  const from = drawShare(high.probability_as_is, lang);
  const to = drawShare(high.probability_set, lang);
  const change =
    from === to ? "same" : high.probability_set > high.probability_as_is ? "rise" : "fall";
  const sentence = (
    <p data-testid="whatif-sentence">
      {t(`whatif.${change}`, {
        cause: causeInText(t, lang, high.cause),
        state: stateName(t, high.cause_state),
        to,
        ...(change === "same" ? {} : { from }),
      })}
    </p>
  );
  const share = drawShare(high.left_out_share, lang);
  if (high.not_accurate) {
    return (
      <div data-testid="whatif-not-accurate">
        <p className="banner banner--warning">{t("whatif.not_accurate", { share })}</p>
        <details>
          <summary>{t("whatif.show_anyway")}</summary>
          {sentence}
          {probabilities}
        </details>
      </div>
    );
  }
  return (
    <>
      {sentence}
      {probabilities}
      <details>
        <summary>{t("causes.details")}</summary>
        <p>{t("whatif.left_out", { share })}</p>
      </details>
    </>
  );
}
