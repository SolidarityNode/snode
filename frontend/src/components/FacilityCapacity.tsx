import { useEffect, useState } from "react";
import { Link } from "react-router";

import { api, unwrap, type Schemas } from "../api/client";
import { useT } from "../i18n/context";
import { percent } from "../map/coverage";
import { capacityRows, type CapacityRow } from "./capacity";
import { ErrorMessage } from "./ErrorMessage";
import { displayUnit, label, measure, num } from "./labels";

type Run = Schemas["RunOut"];

/** A run's warning that a facility delivers more than its capacity (Spec 01 R18). */
type ThroughputWarning = {
  facility_id: string;
  service_id: string;
  throughput_week: number;
  share_of_draws: number;
};

/** A share of the draws; a small one never reads as "0 %". */
function drawShare(value: number, lang: string): string {
  return value > 0 && value < 0.005 ? "<1 %" : percent(value, lang);
}

/**
 * What limits the capacity of a facility for one service, how good the data are and, when the
 * facility delivers more than its capacity, a warning (Spec 01 §8.4, R15–R18; #77). The model
 * finds the bottleneck and the shares; this component only words them.
 */
export function ServiceCapacity({
  row,
  run,
  serviceUnit,
}: {
  row: CapacityRow;
  run: Run;
  serviceUnit: string | null | undefined;
}) {
  const { t, lang } = useT();
  const warnings = (run.diagnostics?.throughput_warnings as ThroughputWarning[] | undefined) ?? [];
  const warning = warnings.find(
    (w) => w.facility_id === row.facility_id && w.service_id === row.service_id,
  );
  const component = label(t, "capacity.component", row.bottleneck);
  const level = label(t, "source", row.level);
  return (
    <>
      <p>
        {row.source === "declared_maximum"
          ? t("capacity.declared", { level })
          : `${
              row.bottleneck_share < 1
                ? t("capacity.limited_share", {
                    component,
                    share: drawShare(row.bottleneck_share, lang),
                  })
                : t("capacity.limited", { component })
            } ${t("capacity.level", { level })}`}
      </p>
      {warning && (
        <p className="banner banner--warning" role="note" data-testid="throughput-warning">
          {t("capacity.throughput_warning", {
            amount: `${num(warning.throughput_week, lang)} ${measure(
              t,
              displayUnit("service units per week", serviceUnit),
            )}`,
            share: drawShare(warning.share_of_draws, lang),
          })}
        </p>
      )}
    </>
  );
}

/**
 * What limits the capacity of a facility today, per service: from the newest finished Paper 1 run
 * of the current situation on a data version, not one with the plain cut-off (as in Find a
 * service, OQ-57).
 */
export function CurrentCapacity({
  dataVersionId,
  facilityId,
  services,
}: {
  dataVersionId: number;
  facilityId: string;
  services: Schemas["CatalogOut"]["services"];
}) {
  const { t } = useT();
  const [found, setFound] = useState<{ run: Run | null; rows: CapacityRow[] } | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let current = true;
    unwrap(
      api.GET("/runs", {
        params: { query: { data_version_id: dataVersionId, baseline: true } },
      }),
    )
      .then(async (runs) => {
        const run = runs.find(
          (r) =>
            r.model_id === "paper1-service-gap" &&
            r.status === "succeeded" &&
            r.w_form !== "cutoff",
        );
        const rows = run ? await capacityRows(run.id) : [];
        if (current) setFound({ run: run ?? null, rows });
      })
      .catch((e: unknown) => {
        if (current) setError(e);
      });
    return () => {
      current = false;
    };
  }, [dataVersionId]);

  if (error) return <ErrorMessage error={error} />;
  if (!found) return <p>{t("common.loading")}</p>;
  const { run } = found;
  const rows = found.rows.filter((r) => r.facility_id === facilityId);
  // A facility that was closed takes no part in the run: there is nothing to explain.
  if (run && rows.length === 0) return null;
  return (
    <div data-testid="facility-capacity">
      <h4>{t("capacity.title")}</h4>
      {run ? (
        <>
          {rows.map((row) => {
            const service = services.find((s) => s.service_id === row.service_id);
            return (
              <div key={row.service_id} data-testid={`capacity-${row.service_id}`}>
                <p>
                  <strong>{service?.name ?? row.service_id}</strong>
                </p>
                <ServiceCapacity row={row} run={run} serviceUnit={service?.service_unit} />
              </div>
            );
          })}
          <p className="muted">
            {t("capacity.from_run")} <Link to={`/runs/${run.id}`}>{t("capacity.open_run")}</Link>
          </p>
        </>
      ) : (
        <p>{t("capacity.no_run")}</p>
      )}
    </div>
  );
}
