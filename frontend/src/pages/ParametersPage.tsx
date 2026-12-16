import { useCallback, useEffect, useState } from "react";

import { ApiError, api, getCatalog, unwrap, type Schemas } from "../api/client";
import { ErrorMessage } from "../components/ErrorMessage";
import { label, num } from "../components/labels";
import { formatDateTime } from "../components/dates";
import { useT, type Translate } from "../i18n/context";

type State = Schemas["ParameterSetOut"];
type ValueRow = Schemas["ValueRowOut"];
type Info = Schemas["ParameterInfoOut"];
type Override = Schemas["OverrideIn"];
type Cells = Record<string, string>;

const KEY_COLUMNS = [
  "group_id",
  "service_id",
  "mode",
  "component",
  "area_id",
  "facility_id",
  "zone_type",
];

/** How a person knows a value, and the distribution family it becomes (ADR 0021; #120). */
const WAYS = { exact: "fixed", three: "pert", counted: "beta", measured: "lognormal" } as const;
type Way = keyof typeof WAYS;

function sameKey(a: Cells, b: Cells): boolean {
  return a.parameter === b.parameter && KEY_COLUMNS.every((c) => (a[c] ?? "") === (b[c] ?? ""));
}

/** A number of a parameter in words: a percentage for shares, else the number and its unit. */
function amount(t: Translate, lang: string, value: number | null | undefined, info?: Info): string {
  if (value === null || value === undefined) return "—";
  // Three significant figures: enough to read a parameter, without the noise of the draws.
  const shown = (x: number) => num(Number(x.toPrecision(3)), lang);
  if (info?.share) return `${shown(value * 100)} %`;
  const unit = info?.unit ? label(t, "params.unit", info.unit) : "";
  return unit ? `${shown(value)} ${unit}` : shown(value);
}

/** How a row is written, in the words of the form (not the family's name). */
function rowText(t: Translate, lang: string, row: Cells, info?: Info): string {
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
function reconcileText(
  t: Translate,
  status: Schemas["ReconciledOut"]["status"],
  vars: { row: string; key: string },
): string {
  if (status === "changed") return t("params.reconcile_changed", vars);
  if (status === "removed") return t("params.reconcile_removed", vars);
  return t("params.reconcile_unresolved", vars);
}

/** The row of the form, in the columns of values.csv, from what the person typed. */
function formRow(base: Cells, way: Way, fields: Cells, share: boolean, source: string): Cells {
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

/**
 * The parameter set of the active data version and its local overrides (ADR 0021; #120).
 * Everyone signed in sees it; analysts and administrators change values. Every number the page
 * shows (medians, intervals) comes from the backend.
 */
export function ParametersPage() {
  const { t, lang } = useT();
  const [state, setState] = useState<State | null>(null);
  const [catalog, setCatalog] = useState<Schemas["CatalogOut"] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [editing, setEditing] = useState<ValueRow | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  const load = useCallback(() => {
    unwrap(api.GET("/parameter-set"))
      .then(async (s) => {
        setState(s);
        setCatalog(await getCatalog(s.data_version_id));
      })
      .catch(setError);
  }, []);
  useEffect(load, [load]);

  if (error instanceof ApiError && error.status === 404) {
    return <p data-testid="params-none">{t("params.none")}</p>;
  }
  if (error) return <ErrorMessage error={error} />;
  if (!state || !catalog) return <p role="status">{t("common.loading")}</p>;

  const info = new Map(state.parameters.map((p) => [p.code, p]));
  const keyText = (key: Record<string, string>) =>
    KEY_COLUMNS.filter((c) => key[c])
      .map((c) => {
        const v = key[c] ?? "";
        if (c === "group_id")
          return v === "ALL"
            ? t("results.all_residents")
            : (catalog.groups.find((g) => g.group_id === v)?.name ?? v);
        if (c === "service_id") return catalog.services.find((s) => s.service_id === v)?.name ?? v;
        if (c === "mode") return label(t, "mode", v);
        if (c === "component") return label(t, "params.component", v);
        if (c === "zone_type") return label(t, "zone_type", v);
        return v;
      })
      .join(", ") || t("params.everyone");
  const current: Override[] = state.overrides.map((o) => ({
    kind: o.kind,
    row: o.row,
    from_operation_data: o.from_operation_data,
  }));

  async function save(overrides: Override[], note = ""): Promise<string[]> {
    try {
      const out = await unwrap(api.POST("/parameter-set/overrides", { body: { overrides, note } }));
      setSaved(out.version);
      setEditing(null);
      load();
      return [];
    } catch (e: unknown) {
      if (e instanceof ApiError && e.problems.length > 0) return e.problems;
      return [e instanceof Error ? e.message : String(e)];
    }
  }
  const without = (row: Cells) =>
    current.filter((o) => o.kind !== "values" || !sameKey(o.row as Cells, row));

  return (
    <section>
      <h1>{t("params.title")}</h1>
      <p>{t("params.intro")}</p>
      <p data-testid="params-version">{t("params.version", { version: state.version })}</p>
      {saved && (
        <p className="banner" role="status">
          {t("params.saved", { version: saved })}
        </p>
      )}

      {state.reconcile.length > 0 && (
        <div className="banner banner--warning" data-testid="params-reconcile">
          <h2>{t("params.reconcile_title")}</h2>
          <ul>
            {state.reconcile.map((r) => (
              <li key={r.row_no} className="first-upper">
                {reconcileText(t, r.status, {
                  row: label(t, "parameter", r.row.parameter ?? ""),
                  key: keyText(r.row),
                })}
                {r.package_row && (
                  <>
                    {" "}
                    {t("params.package_now", {
                      value: rowText(t, lang, r.package_row, info.get(r.row.parameter ?? "")),
                    })}
                  </>
                )}{" "}
                {state.can_edit && (
                  <button type="button" onClick={() => void save(without(r.row))}>
                    {t("params.remove")}
                  </button>
                )}
              </li>
            ))}
          </ul>
          {state.can_edit && (
            <button type="button" onClick={() => void save(current)}>
              {t("params.keep_all")}
            </button>
          )}
        </div>
      )}

      {editing && (
        <OverrideForm
          row={editing}
          info={info.get(editing.parameter)}
          title={`${label(t, "parameter", editing.parameter)}: ${keyText(editing.key)}`}
          onCancel={() => {
            setEditing(null);
          }}
          onSave={(row, fromOperation) =>
            save([...without(row), { kind: "values", row, from_operation_data: fromOperation }])
          }
        />
      )}

      <div className="table-scroll" tabIndex={0}>
        <table data-testid="params-table">
          <caption>{t("params.table_caption")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("params.parameter")}</th>
              <th scope="col">{t("params.applies_to")}</th>
              <th scope="col">{t("params.value")}</th>
              <th scope="col">{t("params.in_package")}</th>
              {state.can_edit && <th scope="col">{t("params.actions")}</th>}
            </tr>
          </thead>
          <tbody>
            {state.values.map((r) => {
              const i = info.get(r.parameter);
              return (
                <tr key={`${r.parameter}|${JSON.stringify(r.key)}`} data-overridden={r.overridden}>
                  <td className="first-upper">{label(t, "parameter", r.parameter)}</td>
                  <td>{keyText(r.key)}</td>
                  <td>
                    {t("params.interval", {
                      median: amount(t, lang, r.median, i),
                      low: amount(t, lang, r.low, i),
                      high: amount(t, lang, r.high, i),
                    })}
                    {r.widened_by != null && (
                      <>
                        <br />
                        <span className="muted" data-testid="widened">
                          {t("params.widened", { factor: num(r.widened_by, lang) })}
                        </span>
                      </>
                    )}
                    {r.overridden && (
                      <>
                        {" "}
                        <span className="badge">{t("params.local")}</span>
                        <br />
                        <span className="muted">
                          {rowText(t, lang, r.effective, i)} · {r.effective.source}
                        </span>
                      </>
                    )}
                  </td>
                  <td>{r.package ? rowText(t, lang, r.package, i) : t("params.added_locally")}</td>
                  {state.can_edit && (
                    <td>
                      <button
                        type="button"
                        onClick={() => {
                          setEditing(r);
                        }}
                      >
                        {t("params.change")}
                      </button>{" "}
                      {r.overridden && (
                        <button type="button" onClick={() => void save(without(r.effective))}>
                          {t("params.undo")}
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <h2>{t("params.history")}</h2>
      {state.sets.length === 0 ? (
        <p className="muted">{t("params.history_none")}</p>
      ) : (
        <ul data-testid="params-history">
          {state.sets.map((s) => (
            <li key={s.version}>
              {t("params.history_item", {
                version: s.version,
                when: formatDateTime(lang, s.created_at),
                who: s.created_by ?? "—",
                rows: s.rows,
              })}
              {s.note && ` — ${s.note}`}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/**
 * Change one value in plain words (maintainer, 2026-12-10): the person says how they know it,
 * never a distribution's name; the form derives the family and says the numbers in words, from
 * the median and interval the backend computes for the row as typed.
 */
function OverrideForm({
  row,
  info,
  title,
  onCancel,
  onSave,
}: {
  row: ValueRow;
  info: Info | undefined;
  title: string;
  onCancel: () => void;
  onSave: (row: Cells, fromOperation: boolean) => Promise<string[]>;
}) {
  const { t, lang } = useT();
  const share = info?.share ?? false;
  const ways = (Object.keys(WAYS) as Way[]).filter((w) =>
    w === "three"
      ? info?.families.includes("pert")
      : (info?.families.includes(WAYS[w]) ?? w === "exact"),
  );
  const [way, setWay] = useState<Way>("three");
  const [fields, setFields] = useState<Cells>({});
  const [source, setSource] = useState("");
  const [fromOperation, setFromOperation] = useState(false);
  const [words, setWords] = useState<string | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const typed = formRow(row.effective, way, fields, share, source);

  const typedKey = JSON.stringify(typed);
  useEffect(() => {
    const cells = JSON.parse(typedKey) as Cells;
    const timer = window.setTimeout(() => {
      unwrap(api.POST("/parameter-set/describe", { body: { row: cells } }))
        .then((d) => {
          setWords(
            d.low === d.high
              ? t("params.says_exact", { value: amount(t, lang, d.median, info) })
              : t("params.says", {
                  median: amount(t, lang, d.median, info),
                  low: amount(t, lang, d.low, info),
                  high: amount(t, lang, d.high, info),
                }),
          );
        })
        .catch(() => {
          setWords(null);
        });
    }, 300);
    return () => {
      window.clearTimeout(timer);
    };
  }, [typedKey, t, lang, info]);

  const input = (name: string, text: string) => (
    <label key={name}>
      {text}{" "}
      <input
        inputMode="decimal"
        value={fields[name] ?? ""}
        onChange={(e) => {
          setFields((f) => ({ ...f, [name]: e.target.value }));
        }}
      />
      {share && name !== "count" && name !== "total" && name !== "gsd" ? " %" : ""}
    </label>
  );

  return (
    <form
      className="panel"
      data-testid="params-form"
      onSubmit={(e) => {
        e.preventDefault();
        void onSave(typed, fromOperation).then(setProblems);
      }}
    >
      <h2>{t("params.form_title", { what: title })}</h2>
      <fieldset>
        <legend>{t("params.how_known")}</legend>
        {ways.map((w) => (
          <label key={w}>
            <input
              type="radio"
              name="way"
              checked={way === w}
              onChange={() => {
                setWay(w);
              }}
            />{" "}
            {label(t, "params.way", w)}
          </label>
        ))}
      </fieldset>
      {way === "exact" && input("value", t("params.field_value"))}
      {way === "three" && (
        <>
          {input("low", t("params.field_low"))}
          {input("most_likely", t("params.field_most_likely"))}
          {input("high", t("params.field_high"))}
        </>
      )}
      {way === "counted" && (
        <>
          {input("count", t("params.field_count"))}
          {input("total", t("params.field_total"))}
        </>
      )}
      {way === "measured" && (
        <>
          {input("median", t("params.field_median"))}
          {input("gsd", t("params.field_factor"))}
        </>
      )}
      <p data-testid="params-words" aria-live="polite">
        {words ?? t("params.says_wait")}
      </p>
      <label>
        {t("params.field_source")}{" "}
        <input
          value={source}
          required
          onChange={(e) => {
            setSource(e.target.value);
          }}
        />
      </label>
      <label>
        <input
          type="checkbox"
          checked={fromOperation}
          onChange={(e) => {
            setFromOperation(e.target.checked);
          }}
        />{" "}
        {t("params.from_operation")}
      </label>
      {problems.length > 0 && (
        <ul className="banner banner--error" role="alert">
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}
      <p>
        <button type="submit">{t("params.save")}</button>{" "}
        <button type="button" onClick={onCancel}>
          {t("params.cancel")}
        </button>
      </p>
    </form>
  );
}
