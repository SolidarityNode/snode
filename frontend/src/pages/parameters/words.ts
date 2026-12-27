/** Words and rows of the Parameters page: the columns of ADR 0021 and how they read. */

import type { Schemas } from "../../api/client";
import { label, num } from "../../components/labels";
import type { Translate } from "../../i18n/context";
import { serverText } from "../../i18n/server";

export type State = Schemas["ParameterSetOut"];
export type ValueRow = Schemas["ValueRowOut"];
export type ServiceRow = Schemas["ServiceRowOut"];
export type Info = Schemas["ParameterInfoOut"];
export type Override = Schemas["OverrideIn"];
export type Cells = Record<string, string>;
/** The names of groups and services, to say what a row applies to. */
export type Names = {
  groups: { group_id: string; name: string }[];
  services: { service_id: string; name: string }[];
};

export const KEY_COLUMNS = [
  "group_id",
  "service_id",
  "mode",
  "component",
  "area_id",
  "facility_id",
  "zone_type",
];

/** How a person knows a value, and the distribution family it becomes (ADR 0021; #120). */
export const WAYS = {
  exact: "fixed",
  three: "pert",
  counted: "beta",
  measured: "lognormal",
} as const;
export type Way = keyof typeof WAYS;

export function sameKey(a: Cells, b: Cells): boolean {
  return a.parameter === b.parameter && KEY_COLUMNS.every((c) => (a[c] ?? "") === (b[c] ?? ""));
}

/** A number of a parameter in words: a percentage for shares, else the number and its unit. */
export function amount(
  t: Translate,
  lang: string,
  value: number | null | undefined,
  info?: Info,
): string {
  if (value === null || value === undefined) return "—";
  // Three significant figures: enough to read a parameter, without the noise of the draws.
  const shown = (x: number) => num(Number(x.toPrecision(3)), lang);
  if (info?.share) return `${shown(value * 100)} %`;
  const unit = info?.unit ? label(t, "params.unit", info.unit) : "";
  return unit ? `${shown(value)} ${unit}` : shown(value);
}

/** How a row is written, in the words of the form (not the family's name). */
export function rowText(t: Translate, lang: string, row: Cells, info?: Info): string {
  const n = (c: string) => amount(t, lang, row[c] === "" ? null : Number(row[c]), info);
  switch (row.family) {
    case "fixed":
      return t("params.text_exact", { value: n("value") });
    case "pert":
    case "triangular":
      return t("params.text_three", {
        low: n("low"),
        most_likely: n("most_likely"),
        high: n("high"),
      });
    case "beta":
      return t("params.text_counted", {
        count: row.alpha ?? "",
        total: Number(row.alpha) + Number(row.beta),
      });
    case "lognormal":
      return t("params.text_measured", { median: n("median"), factor: row.gsd ?? "" });
    default:
      return row.family ?? "";
  }
}

/** What happened to an override after a package change, in words (ADR 0021). */
export function reconcileText(
  t: Translate,
  status: Schemas["ReconciledOut"]["status"],
  vars: { row: string; key: string },
): string {
  if (status === "changed") return t("params.reconcile_changed", vars);
  if (status === "matches") return t("params.reconcile_matches", vars);
  if (status === "removed") return t("params.reconcile_removed", vars);
  return t("params.reconcile_unresolved", vars);
}

/** The row of the form, in the columns of values.csv, from what the person typed. */
export function formRow(
  base: Cells,
  way: Way,
  fields: Cells,
  share: boolean,
  source: string,
): Cells {
  const value = (c: string) => {
    const x = Number((fields[c] ?? "").replace(",", "."));
    return share ? String(x / 100) : String(x);
  };
  const row: Cells = {
    parameter: base.parameter ?? "",
    ...Object.fromEntries(KEY_COLUMNS.map((c) => [c, base[c] ?? ""])),
    family: WAYS[way],
    source,
  };
  if (way === "exact") row.value = value("value");
  if (way === "three") {
    row.low = value("low");
    row.most_likely = value("most_likely");
    row.high = value("high");
  }
  if (way === "counted") {
    const count = Number(fields.count);
    row.alpha = String(count);
    row.beta = String(Number(fields.total) - count);
  }
  if (way === "measured") {
    row.median = value("median");
    row.gsd = (fields.gsd ?? "").replace(",", ".");
  }
  return row;
}

/** Fixed vocabularies of the key columns; groups, services and places come from the data. */
export const KEY_VALUES: Record<string, string[]> = {
  mode: ["walk", "car", "public_transport"],
  component: ["places", "staff_hours", "opening_hours"],
  zone_type: ["urban", "peri_urban", "rural"],
};
/** Modes for which a staff-travel service needs a time limit of the staff's trip (ADR 0021). */
export const STAFF_MODES = ["walk", "car"] as const;
export const COMPONENTS = ["places", "staff_hours", "opening_hours"] as const;

/** What one key column of a row says, in words. */
export function keyWord(t: Translate, catalog: Names, column: string, value: string): string {
  if (column === "group_id")
    return value === "ALL"
      ? t("results.all_residents")
      : (catalog.groups.find((g) => g.group_id === value)?.name ?? value);
  if (column === "service_id")
    return catalog.services.find((s) => s.service_id === value)?.name ?? value;
  if (column === "mode") return label(t, "mode", value);
  if (column === "component") return label(t, "params.component", value);
  if (column === "zone_type") return label(t, "zone_type", value);
  return value;
}

/** What a row applies to, in words; "everyone" when no key column is filled. */
export function keyText(t: Translate, catalog: Names, key: Cells): string {
  return (
    KEY_COLUMNS.filter((c) => key[c])
      .map((c) => keyWord(t, catalog, c, key[c] ?? ""))
      .join(", ") || t("params.everyone")
  );
}

/** A row of services.csv in words. */
export function serviceText(t: Translate, lang: string, row: Cells): string {
  return t("params.service_text", {
    who: label(t, "params.who", row.who_travels),
    minutes: num(Number(row.visit_length_min), lang),
    limits: COMPONENTS.filter((c) => row[`uses_${c}`] === "true")
      .map((c) => label(t, "params.component", c))
      .join(", "),
  });
}

/**
 * The rows in reading order: a value the installation added stands after the package's rows of
 * the same parameter that share its required key columns (a walking time limit after the other
 * walking ones), not at the end of the table.
 */
export function readingOrder(rows: ValueRow[], info: Map<string, Info>): ValueRow[] {
  const out = rows.filter((r) => r.package);
  for (const added of rows.filter((r) => !r.package)) {
    const required = info.get(added.parameter)?.required ?? [];
    const same = (r: ValueRow) => r.parameter === added.parameter;
    let at = out.findLastIndex((r) => same(r) && required.every((c) => r.key[c] === added.key[c]));
    if (at < 0) at = out.findLastIndex(same);
    out.splice(at < 0 ? out.length : at + 1, 0, added);
  }
  return out;
}

/**
 * A problem of an override set, in words: "override row 2" becomes the row it names, and a line
 * of the package's files becomes "In the data package".
 */
export function problemText(
  t: Translate,
  catalog: Schemas["CatalogOut"],
  sent: Override[],
  problem: string,
): string {
  const services = Object.fromEntries(catalog.services.map((s) => [s.service_id, s.name]));
  return serverText(t, problem, services)
    .replace(/override row (\d+)/g, (text, n: string) => {
      const o = sent[Number(n) - 1];
      if (!o) return text;
      const row = o.row as Cells;
      return o.kind === "services"
        ? t("params.service_row", { service: services[row.service_id ?? ""] ?? "" })
        : `${label(t, "parameter", row.parameter)} (${keyText(t, catalog, row)})`;
    })
    .replace(/parameters\/(values|services)\.csv line \d+/g, t("params.in_package"));
}
