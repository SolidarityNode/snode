import { useEffect, useState } from "react";

import { ApiError, api, unwrap, type Schemas } from "../api/client";
import { useT } from "../i18n/context";
import { ErrorMessage } from "./ErrorMessage";
import { changeText, displayUnit, intervalText, label } from "./labels";
import { meaningOf, type MeaningContext } from "./meaning";
import { ResultWords } from "./ResultWords";
import { ServerMessage } from "./ServerMessage";

type Total = Schemas["TotalRow"];

/**
 * Totals over the municipality's spatial units for the chosen group and service, each with its
 * range (Spec 01 §4.5; ADR 0017; #83). The backend gives them, added draw by draw (#82); nothing
 * is added here. Only additive indicators have a total: a run without one shows no panel.
 */
export function MunicipalityTotals({
  run,
  context,
  interval,
  unitNames,
}: {
  run: Pick<Schemas["RunOut"], "id" | "indicators" | "is_baseline">;
  /** Group and service in words; its indicator is not used. */
  context: MeaningContext & { service: string };
  interval: string;
  /** Names of the spatial units, by id. */
  unitNames: Record<string, string>;
}) {
  const { t, lang } = useT();
  const [totals, setTotals] = useState<Total[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const additive = run.indicators.filter((i) => i.additive);
  const needed = additive.length > 0;

  useEffect(() => {
    if (!needed) return;
    let left = false;
    unwrap(api.GET("/runs/{run_id}/totals", { params: { path: { run_id: run.id } } }))
      .then((rows) => {
        if (!left) setTotals(rows);
      })
      .catch((e: unknown) => {
        if (!left) setError(e);
      });
    return () => {
      left = true;
    };
  }, [run.id, needed]);

  if (!needed) return null;
  const chosen = new Map(
    (totals ?? [])
      .filter((r) => r.group_id === context.group && r.service_id === context.service)
      .map((r) => [r.indicator, r]),
  );
  const missing = [...new Set([...chosen.values()].flatMap((r) => r.missing_units))].sort();
  const gap = chosen.get("service_gap");
  // A scenario run gives every total also without the scenario (#43); an earlier run does not.
  const withEffect = [...chosen.values()].some((r) => r.difference != null);
  const words = meaningOf(
    t,
    lang,
    { ...context, indicator: "service_gap", area: "municipality" },
    "",
    gap?.median,
  );

  return (
    <section className="panel" aria-labelledby="totals-title" data-testid="municipality-totals">
      <h3 id="totals-title">{t("totals.title")}</h3>
      {error instanceof ApiError && error.status === 409 ? (
        // A run made before totals were stored (#82): not a fault, the text says what to do.
        <div className="muted">
          <ServerMessage text={error.message} />
        </div>
      ) : error ? (
        <ErrorMessage error={error} />
      ) : totals === null ? (
        <p role="status">{t("common.loading")}</p>
      ) : chosen.size === 0 ? (
        <p className="muted">{t("totals.none")}</p>
      ) : (
        <>
          <p className="muted">
            {t("details.lens", { group: context.groupName, service: context.serviceName })}
          </p>
          <ResultWords items={[{ meaning: words }]} />
          <div className="table-scroll" tabIndex={0}>
            <table data-testid="totals-table">
              <thead>
                <tr>
                  <th scope="col">{t("results.indicator")}</th>
                  <th scope="col">
                    {t(run.is_baseline ? "totals.column" : "totals.column_scenario", { interval })}
                  </th>
                  {withEffect && (
                    <>
                      <th scope="col">{t("totals.column_without")}</th>
                      <th scope="col">{t("totals.column_difference")}</th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {additive.map((i) => {
                  const r = chosen.get(i.id);
                  const unit = displayUnit(i.unit, context.serviceUnit);
                  return (
                    <tr key={i.id}>
                      <th scope="row">{label(t, "indicator", i.id)}</th>
                      <td>{intervalText(t, lang, r?.median, r?.low, r?.high, unit)}</td>
                      {withEffect && (
                        <>
                          <td>
                            {intervalText(
                              t,
                              lang,
                              r?.baseline,
                              r?.baseline_low,
                              r?.baseline_high,
                              unit,
                            )}
                          </td>
                          <td>
                            {r?.difference == null
                              ? "—"
                              : changeText(
                                  t,
                                  lang,
                                  { ...r, changed: (r.changed_share ?? 0) > 0 },
                                  unit,
                                  i.better,
                                )}
                          </td>
                        </>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {missing.length > 0 && (
            <p className="banner banner--warning" role="note" data-testid="totals-missing">
              {t("totals.missing", { units: missing.map((u) => unitNames[u] ?? u).join(", ") })}
            </p>
          )}
          <p className="muted">{t("totals.range_note")}</p>
          <p className="muted">{t("totals.supply_note")}</p>
        </>
      )}
    </section>
  );
}
