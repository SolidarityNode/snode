import { useT } from "../i18n/context";
import { drawShare } from "../map/coverage";
import {
  CAUSES,
  CAUSE_STATES,
  causeName,
  stateName,
  type Cause,
  type ExplanationRow,
  type StatementRow,
} from "./causes";
import { ErrorMessage } from "./ErrorMessage";
import { num, signed } from "./labels";
import { useRunTable } from "./useRunTable";

/**
 * Why the service gap of one spatial unit is high (Spec 01 §4.4, R26; OQ-50, #90): its standing
 * difficulties, what a high gap depends on, and how often each cause is low, medium or high in the
 * draws with a high gap, next to all the draws and to the whole area. Everything is read as the
 * model counted it (run tables `gap_explanations` and `gap_statements`).
 */
export function GapExplanation({
  runId,
  unit,
  group,
  service,
  supply,
  staffTravel,
  withScenario = false,
}: {
  runId: string;
  unit: string;
  group: string;
  service: string;
  /** The computed supply with its range: a result shown next to the causes, not one of them (R19). */
  supply: string;
  staffTravel: boolean;
  /** The run has a scenario: say how likely a high gap is without it (#43). */
  withScenario?: boolean;
}) {
  const { t, lang } = useT();
  const explanations = useRunTable(runId, "gap_explanations");
  const statements = useRunTable(runId, "gap_statements");

  function content() {
    const error = explanations.error ?? statements.error;
    if (error) return <ErrorMessage error={error} />;
    if (!explanations.rows || !statements.rows) return <p role="status">{t("common.loading")}</p>;
    if (statements.rows.length === 0) return <p>{t("why.no_table")}</p>;

    const here = (r: ExplanationRow | StatementRow) =>
      r.unit_id === unit && r.group_id === group && r.service_id === service;
    const own = statements.rows.filter(here);
    const first = own[0];
    if (!first) return <p>{t("why.no_demand")}</p>;
    const byCause = new Map(own.map((r) => [r.cause, r]));
    const standing = CAUSES.flatMap((c) => {
      const row = byCause.get(c);
      return row?.standing_difficulty ? [row] : [];
    });
    const dependence = own.find((r) => r.depends_on);
    const high = explanations.rows.filter((r) => here(r) && r.gap_state === "High");
    const share = high[0];

    return (
      <>
        <p>
          {share
            ? t("why.high_share", {
                unit: drawShare(share.gap_state_share, lang),
                area: drawShare(share.area_gap_state_share, lang),
              })
            : t("why.never_high")}{" "}
          {withScenario && (
            <HighShareEffect runId={runId} unit={unit} group={group} service={service} />
          )}
          {t("why.supply", { supply })}
        </p>
        {standing.length > 0 && (
          <div data-testid="why-standing">
            <p className="note">{t("why.standing")}</p>
            <ul>
              {standing.map((r) => (
                <li key={r.cause}>
                  {t(`why.standing.${r.cause}`, { share: drawShare(r.adverse_share, lang) })}
                </li>
              ))}
            </ul>
          </div>
        )}
        {dependence && (
          <p data-testid="why-depends">
            {t("why.depends", { what: t(dependsKey(dependence.cause, staffTravel)) })}{" "}
            <span className="muted">
              {t("why.depends_measure", {
                points: num(Math.round(dependence.separation ?? 0), lang),
              })}
            </span>
          </p>
        )}
        {share && standing.length === 0 && !dependence && <p>{t("why.none")}</p>}
        {first.high_draws === first.draws && <p>{t("why.always_high")}</p>}
        {high.length > 0 && <Shares rows={high} />}
        {staffTravel && <p className="muted">{t("why.staff_travel")}</p>}
        <p className="muted">{t("why.note")}</p>
      </>
    );
  }

  return (
    <section aria-labelledby="why-title" data-testid="gap-explanation">
      <h4 id="why-title">{t("why.title")}</h4>
      {content()}
    </section>
  );
}

/** How likely a high gap is without the scenario, and the difference of the two shares (#43). */
function HighShareEffect({
  runId,
  unit,
  group,
  service,
}: {
  runId: string;
  unit: string;
  group: string;
  service: string;
}) {
  const { t, lang } = useT();
  const { rows } = useRunTable(runId, "effect_shares");
  const row = rows?.find(
    (r) =>
      r.unit_id === unit &&
      r.group_id === group &&
      r.service_id === service &&
      r.indicator === "service_gap_state" &&
      r.state === "High",
  );
  if (!row) return null; // a run made before the table existed says nothing here
  const points = t("why.share_change", { amount: signed(row.difference * 100, lang) });
  const difference =
    row.difference === 0
      ? t("result.no_change")
      : t(row.difference < 0 ? "result.better" : "result.worse", { amount: points });
  return (
    <span data-testid="why-high-effect">
      {t("why.high_effect", { without: drawShare(row.without, lang), difference })}{" "}
    </span>
  );
}

/** For a service whose staff travel, access without a car is the staff's access (R12). */
function dependsKey(cause: Cause, staffTravel: boolean) {
  return staffTravel && cause !== "demand" && cause !== "capacity_in_reach"
    ? "why.depends.staff"
    : (`why.depends.${cause}` as const);
}

/** The shares of every cause's states in the draws with a high gap, next to all the draws. */
function Shares({ rows }: { rows: ExplanationRow[] }) {
  const { t, lang } = useT();
  const cells = new Map(rows.map((r) => [`${r.cause}.${r.cause_state}`, r]));
  return (
    <div className="table-scroll" tabIndex={0}>
      <table data-testid="why-shares">
        <caption>{t("why.table")}</caption>
        <thead>
          <tr>
            <th rowSpan={2} scope="col">
              {t("why.col.cause")}
            </th>
            <th rowSpan={2} scope="col">
              {t("why.col.state")}
            </th>
            <th colSpan={2} scope="colgroup">
              {t("why.col.unit")}
            </th>
            <th colSpan={2} scope="colgroup">
              {t("why.col.area")}
            </th>
          </tr>
          <tr>
            <th scope="col">{t("why.col.high")}</th>
            <th scope="col">{t("why.col.all")}</th>
            <th scope="col">{t("why.col.high")}</th>
            <th scope="col">{t("why.col.all")}</th>
          </tr>
        </thead>
        {CAUSES.map((cause) => (
          <tbody key={cause}>
            {CAUSE_STATES.map((state, i) => {
              const r = cells.get(`${cause}.${state}`);
              if (!r) return null;
              return (
                <tr key={state}>
                  {i === 0 && (
                    <th rowSpan={CAUSE_STATES.length} scope="rowgroup">
                      {causeName(t, cause)}
                    </th>
                  )}
                  <th scope="row">
                    {r.adverse
                      ? t("why.adverse", { state: stateName(t, state) })
                      : stateName(t, state)}
                  </th>
                  {[r.unit, r.unit_all, r.area, r.area_all].map((value, column) => (
                    <td key={column}>{drawShare(value, lang)}</td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        ))}
      </table>
    </div>
  );
}
