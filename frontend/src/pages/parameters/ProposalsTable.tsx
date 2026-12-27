import type { ReactNode } from "react";

import type { Schemas } from "../../api/client";
import { label } from "../../components/labels";
import { useT } from "../../i18n/context";
import { amount, keyText, rowText, serviceText, type Cells, type Info } from "./words";

export type Proposals = Schemas["ProposalsOut"];
export type ProposalRow = Schemas["ProposalRowOut"];

/**
 * The rows of a submission of parameter overrides (ADR 0014 A10): the package's value next to
 * the proposed one, both with their interval and as the person wrote them. The installation and
 * the hub show the same table; `extra` adds what the hub decides about a conflict.
 */
export function ProposalsTable({
  proposals,
  extra,
}: {
  proposals: Proposals;
  extra?: (row: ProposalRow) => ReactNode;
}) {
  const { t } = useT();
  const info = new Map(proposals.parameters.map((p) => [p.code, p]));
  const service = (id: string | undefined) =>
    proposals.services.find((s) => s.service_id === id)?.name ?? id ?? "";
  return (
    <div className="table-scroll" tabIndex={0}>
      <table data-testid="proposals">
        <caption>{t("proposals.caption")}</caption>
        <thead>
          <tr>
            <th scope="col">{t("params.parameter")}</th>
            <th scope="col">{t("params.applies_to")}</th>
            <th scope="col">{t("params.in_package")}</th>
            <th scope="col">{t("proposals.proposed")}</th>
          </tr>
        </thead>
        <tbody>
          {proposals.rows.map((r) => {
            const known = info.get(r.row.parameter ?? "");
            return (
              <tr key={r.row_no} data-conflict={r.conflict}>
                <th scope="row" className="first-upper">
                  {r.kind === "services"
                    ? t("params.configuration")
                    : label(t, "parameter", r.row.parameter ?? "")}
                </th>
                <td>
                  {r.kind === "services" ? service(r.row.service_id) : keyText(t, proposals, r.row)}
                </td>
                <td>
                  <ValueText
                    kind={r.kind}
                    row={r.package_row}
                    range={r.package_range}
                    info={known}
                    none={t("proposals.not_in_package")}
                  />
                </td>
                <td>
                  <ValueText kind={r.kind} row={r.row} range={r.range} info={known} />
                  {r.kind === "services" && (
                    <>
                      <br />
                      <span className="muted">{r.source || t("proposals.no_source")}</span>
                    </>
                  )}
                  {extra?.(r)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** One value: its most likely value with the range, how it was written and its source. */
export function ValueText({
  kind,
  row,
  range,
  info,
  none = "—",
}: {
  kind: ProposalRow["kind"];
  row: Cells | null;
  range: Schemas["RangeOut"] | null | undefined;
  info: Info | undefined;
  none?: string;
}) {
  const { t, lang } = useT();
  if (!row) return <>{none}</>;
  if (kind === "services") return <span className="first-upper">{serviceText(t, lang, row)}</span>;
  return (
    <>
      {range &&
        t("params.interval", {
          median: amount(t, lang, range.median, info),
          low: amount(t, lang, range.low, info),
          high: amount(t, lang, range.high, info),
        })}
      <br />
      <span className="muted">
        {rowText(t, lang, row, info)} · {row.source}
      </span>
    </>
  );
}
