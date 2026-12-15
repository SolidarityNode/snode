import { useEffect, useState } from "react";

import { api, unwrap } from "../api/client";
import { useT, type MessageKey } from "../i18n/context";
import { displayUnit, measure, num } from "./labels";

/** One row of the run table `change_causes` (OQ-60, #313), as the model writes it. */
export type CauseRow = {
  unit_id: string;
  group_id: string;
  service_id: string;
  car_access_class: string;
  who_travels: "residents" | "staff";
  [column: string]: string | number;
};

const PARTS = ["change", "trip", "hours", "capacity", "competition"] as const;
type Part = (typeof PARTS)[number];
/** Values below this round to 0 with two decimals: "no change". */
const SMALL = 0.005;

function value(row: CauseRow, part: Part, stat: "median" | "low" | "high"): number {
  return Number(row[`${part}_${stat}`]);
}

/** A signed number, "+0.9" or "−0.7", or "0". */
function signed(v: number, lang: string): string {
  if (Math.abs(v) < SMALL) return num(0, lang);
  return `${v > 0 ? "+" : "−"}${num(Math.abs(v), lang)}`;
}

/**
 * Why a scenario changes the supply of each spatial unit (Spec 01 §8.4; OQ-60, #313): one sentence
 * per unit for the chosen group and service, naming the trip to the facilities and hours per person
 * at the facilities, with the details (capacity, competition) and every range on request. The
 * numbers are the model's (run table `change_causes`); this component only words them.
 */
export function ChangeCauses({
  runId,
  group,
  service,
  units,
  serviceUnit,
  serviceName,
}: {
  runId: string;
  group: string;
  service: string;
  units: { id: string; name: string }[];
  serviceUnit: string | null | undefined;
  serviceName: string;
}) {
  const { t, lang } = useT();
  const [rows, setRows] = useState<CauseRow[] | null>(null);

  useEffect(() => {
    unwrap(
      api.GET("/runs/{run_id}/tables/{name}", {
        params: { path: { run_id: runId, name: "change_causes" } },
      }),
    )
      .then((r) => {
        setRows(r as CauseRow[]);
      })
      .catch(() => {
        setRows([]); // a run made before #313 has no causes: the section is left out
      });
  }, [runId]);

  if (rows === null || rows.length === 0) return null;
  const unitWords = measure(t, displayUnit("service units per week", serviceUnit));
  const names = new Map(units.map((u) => [u.id, u.name]));
  const shown = rows
    .filter(
      (r) =>
        r.group_id === group &&
        r.service_id === service &&
        r.car_access_class === "total" &&
        names.has(r.unit_id),
    )
    .filter((r) =>
      (["median", "low", "high"] as const).some((s) => Math.abs(value(r, "change", s)) >= SMALL),
    )
    .sort(
      (a, b) => Math.abs(value(b, "change", "median")) - Math.abs(value(a, "change", "median")),
    );

  // The most likely value (signed, or without its sign after "rises by") and its range, signed.
  const range = (r: CauseRow, part: Part, unsigned = false) => {
    const median = value(r, part, "median");
    const none = (["median", "low", "high"] as const).every(
      (s) => Math.abs(value(r, part, s)) < SMALL,
    );
    if (none) return t("result.no_change");
    const shown = unsigned ? num(Math.abs(median), lang) : signed(median, lang);
    return t("causes.range", {
      value: unitWords ? `${shown} ${unitWords}` : shown,
      low: signed(value(r, part, "low"), lang),
      high: signed(value(r, part, "high"), lang),
    });
  };

  function sentence(r: CauseRow): string {
    const change = value(r, "change", "median");
    const head = t(change >= 0 ? "causes.rises" : "causes.falls", {
      unit: names.get(r.unit_id) ?? r.unit_id,
      service: serviceName,
      amount: range(r, "change", true),
    });
    const trip = value(r, "trip", "median");
    const hours = value(r, "hours", "median");
    const who = r.who_travels === "staff" ? "trip_staff" : "trip";
    const clauses: { text: string; up: boolean }[] = [];
    if (Math.abs(trip) >= SMALL) {
      clauses.push({
        text: t(`causes.${who}.${trip > 0 ? "better" : "worse"}` as MessageKey, {
          amount: signed(trip, lang),
        }),
        up: trip > 0,
      });
    }
    if (Math.abs(hours) >= SMALL) {
      clauses.push({
        text: t(`causes.hours.${hours > 0 ? "rise" : "fall"}`, { amount: signed(hours, lang) }),
        up: hours > 0,
      });
    }
    const [first, second] = clauses;
    if (first === undefined) return head;
    const joined =
      second === undefined
        ? first.text
        : `${first.text}${t(first.up === second.up ? "causes.and" : "causes.but")}${second.text}`;
    return `${head} ${joined.charAt(0).toLocaleUpperCase(lang) + joined.slice(1)}.`;
  }

  return (
    <div className="panel" data-testid="change-causes">
      <h3>{t("causes.title")}</h3>
      <p className="muted">{t("causes.intro")}</p>
      {shown.length === 0 ? (
        <p>{t("causes.none", { service: serviceName })}</p>
      ) : (
        <ul>
          {shown.map((r) => (
            <li key={r.unit_id}>
              <p>{sentence(r)}</p>
              <details>
                <summary>{t("causes.details")}</summary>
                <table>
                  <tbody>
                    {PARTS.map((part) => (
                      <tr key={part}>
                        <th scope="row">
                          {t(
                            part === "trip" && r.who_travels === "staff"
                              ? "causes.row.trip_staff"
                              : `causes.row.${part}`,
                          )}
                        </th>
                        <td>{range(r, part)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </details>
            </li>
          ))}
        </ul>
      )}
      <p className="muted">{t("causes.note")}</p>
    </div>
  );
}
