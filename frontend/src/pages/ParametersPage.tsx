import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";

import { ApiError, api, getCatalog, unwrap, type Schemas } from "../api/client";
import { ErrorMessage } from "../components/ErrorMessage";
import { label, num } from "../components/labels";
import { formatDateTime } from "../components/dates";
import { useT } from "../i18n/context";
import { AddRowForm } from "./parameters/AddRowForm";
import { OverrideForm } from "./parameters/OverrideForm";
import { ServiceSearchDefault } from "./parameters/ServiceSearchDefault";
import { ServiceForm } from "./parameters/ServiceForm";
import {
  amount,
  keyText,
  problemText,
  readingOrder,
  reconcileText,
  rowText,
  sameKey,
  serviceText,
  type Cells,
  type Override,
  type ServiceRow,
  type State,
  type ValueRow,
} from "./parameters/words";

/** The form that is open: change a row, add a more specific one, or configure a service. */
type Open = { form: "change" | "add"; row: ValueRow } | { form: "service"; service: ServiceRow };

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
  const [open, setOpen] = useState<Open | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [saved, setSaved] = useState<Schemas["SavedOut"] | null>(null);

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
  const places = (key: Cells) => keyText(t, catalog, key);
  const serviceName = (id: string) => catalog.services.find((s) => s.service_id === id)?.name ?? id;
  const current: Override[] = state.overrides.map((o) => ({
    kind: o.kind,
    row: o.row,
    from_operation_data: o.from_operation_data,
    source: o.source,
  }));

  const save = async (overrides: Override[], note = ""): Promise<string[]> => {
    try {
      const out = await unwrap(api.POST("/parameter-set/overrides", { body: { overrides, note } }));
      setSaved(out);
      setProblems([]);
      setOpen(null);
      load();
      return [];
    } catch (e: unknown) {
      if (e instanceof ApiError && e.problems.length > 0)
        return e.problems.map((p) => problemText(t, catalog, overrides, p));
      return [e instanceof Error ? e.message : String(e)];
    }
  };
  /** Save from a button of the page itself: a refusal is shown at its top. */
  const saveHere = (overrides: Override[]) => {
    void save(overrides).then((found) => {
      setProblems(found);
      if (found.length > 0) setSaved(null);
    });
  };
  const without = (row: Cells) =>
    current.filter((o) => o.kind !== "values" || !sameKey(o.row as Cells, row));
  /**
   * The changes without that of a service. The local time limits of its staff's trip go with it
   * unless the staff still travel without the change, because they apply only then (ADR 0021);
   * `whoTravels` is undefined for a service the data no longer have.
   */
  const withoutService = (id: string, whoTravels: string | undefined) =>
    current.filter((o) => {
      if (o.row.service_id !== id) return true;
      if (o.kind === "services") return false;
      return whoTravels === "staff" || o.row.parameter !== "t0_staff";
    });
  const close = () => {
    setOpen(null);
  };

  return (
    <section>
      <h1>{t("params.title")}</h1>
      <p>{t("params.intro")}</p>
      <p data-testid="params-version">{t("params.version", { version: state.version })}</p>
      {saved && (
        <div className="banner" role="status">
          <p>{t("params.saved", { version: saved.version })}</p>
          {saved.submission ? (
            <p>
              {t(saved.submission.status === "draft" ? "params.saved_draft" : "params.saved_sent")}{" "}
              <Link to={`/submissions/${saved.submission.id}`}>{t("params.see_submission")}</Link>
            </p>
          ) : (
            <p>{t("params.saved_nothing_sent")}</p>
          )}
        </div>
      )}

      {problems.length > 0 && (
        <div className="banner banner--warning" role="alert" data-testid="params-problems">
          <p>{t("params.not_saved")}</p>
          <ul>
            {problems.map((p) => (
              <li key={p} className="first-upper">
                {p}
              </li>
            ))}
          </ul>
        </div>
      )}

      {state.reconcile.length > 0 && (
        <div className="banner banner--warning" data-testid="params-reconcile">
          <h2>{t("params.reconcile_title")}</h2>
          <ul>
            {state.reconcile.map((r) => (
              <li key={r.row_no} className="first-upper">
                {reconcileText(
                  t,
                  r.status,
                  r.kind === "services"
                    ? { row: t("params.configuration"), key: serviceName(r.row.service_id ?? "") }
                    : { row: label(t, "parameter", r.row.parameter ?? ""), key: places(r.row) },
                )}
                {r.package_row && (
                  <>
                    {" "}
                    {t("params.package_now", {
                      value:
                        r.kind === "services"
                          ? serviceText(t, lang, r.package_row)
                          : rowText(t, lang, r.package_row, info.get(r.row.parameter ?? "")),
                    })}
                  </>
                )}{" "}
                {state.can_edit && (
                  <button
                    type="button"
                    onClick={() => {
                      saveHere(
                        r.kind === "services"
                          ? withoutService(r.row.service_id ?? "", r.package_row?.who_travels)
                          : without(r.row),
                      );
                    }}
                  >
                    {t("params.remove")}
                  </button>
                )}
              </li>
            ))}
          </ul>
          {state.can_edit && (
            <button
              type="button"
              onClick={() => {
                saveHere(current);
              }}
            >
              {t("params.keep_all")}
            </button>
          )}
        </div>
      )}

      {open?.form === "change" && (
        <OverrideForm
          key={JSON.stringify(open.row.effective)}
          cells={open.row.effective}
          info={info.get(open.row.parameter)}
          localOnly={open.row.local_only}
          title={t("params.form_title", {
            what: `${label(t, "parameter", open.row.parameter)}: ${places(open.row.key)}`,
          })}
          onCancel={close}
          onSave={(row, fromOperation) =>
            save([
              ...without(row),
              { kind: "values", row, from_operation_data: fromOperation, source: "" },
            ])
          }
        />
      )}
      {open?.form === "add" && (
        <AddRowForm
          key={JSON.stringify(open.row.effective)}
          from={open.row}
          state={state}
          catalog={catalog}
          onCancel={close}
          onSave={(row, fromOperation) =>
            save([
              ...current,
              { kind: "values", row, from_operation_data: fromOperation, source: "" },
            ])
          }
        />
      )}
      {open?.form === "service" && (
        <ServiceForm
          key={open.service.service_id}
          service={open.service}
          name={serviceName(open.service.service_id)}
          state={state}
          onCancel={close}
          onSave={(row, staffLimits, source, fromOperation) =>
            save(
              [
                ...withoutService(open.service.service_id, row.who_travels),
                { kind: "services", row, from_operation_data: fromOperation, source },
                ...staffLimits.map((r) => ({
                  kind: "values" as const,
                  row: r,
                  from_operation_data: fromOperation,
                  source: "",
                })),
              ],
              `${serviceName(open.service.service_id)}: ${source}`,
            )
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
            {readingOrder(state.values, info).map((r) => {
              const i = info.get(r.parameter);
              return (
                <tr key={`${r.parameter}|${JSON.stringify(r.key)}`} data-overridden={r.overridden}>
                  <td className="first-upper">{label(t, "parameter", r.parameter)}</td>
                  <td>{places(r.key)}</td>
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
                        <span className="badge">{t("params.local")}</span>{" "}
                        {r.local_only && <LocalOnly />}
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
                          setOpen({ form: "change", row: r });
                        }}
                      >
                        {t("params.change")}
                      </button>{" "}
                      {i && i.required.length + i.optional.length > 0 && (
                        <button
                          type="button"
                          onClick={() => {
                            setOpen({ form: "add", row: r });
                          }}
                        >
                          {t("params.add")}
                        </button>
                      )}{" "}
                      {r.overridden && (
                        <button
                          type="button"
                          onClick={() => {
                            saveHere(without(r.effective));
                          }}
                        >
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

      <h2>{t("params.services")}</h2>
      <p>{t("params.services_intro")}</p>
      <div className="table-scroll" tabIndex={0}>
        <table data-testid="params-services">
          <caption>{t("params.services_caption")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("results.service")}</th>
              <th scope="col">{t("params.value")}</th>
              <th scope="col">{t("params.in_package")}</th>
              {state.can_edit && <th scope="col">{t("params.actions")}</th>}
            </tr>
          </thead>
          <tbody>
            {state.services.map((s) => (
              <tr key={s.service_id} data-overridden={s.overridden}>
                <td>{serviceName(s.service_id)}</td>
                <td>
                  <span className="first-upper">{serviceText(t, lang, s.effective)}</span>
                  {s.overridden && (
                    <>
                      {" "}
                      <span className="badge">{t("params.local")}</span>{" "}
                      {s.local_only && <LocalOnly />}
                    </>
                  )}
                </td>
                <td>{s.package ? serviceText(t, lang, s.package) : t("params.added_locally")}</td>
                {state.can_edit && (
                  <td>
                    <button
                      type="button"
                      onClick={() => {
                        setOpen({ form: "service", service: s });
                      }}
                    >
                      {t("params.change")}
                    </button>{" "}
                    {s.overridden && (
                      <button
                        type="button"
                        onClick={() => {
                          saveHere(withoutService(s.service_id, s.package?.who_travels));
                        }}
                      >
                        {t("params.undo")}
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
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
              {s.submission && (
                <>
                  {" · "}
                  <Link to={`/submissions/${s.submission.id}`}>{t("params.submission")}</Link>:{" "}
                  <span className={`badge badge--sub-${s.submission.status}`}>
                    {label(t, "sub.status", s.submission.status)}
                  </span>
                  {s.submission.published_in &&
                    ` (${t("sub.published_in", { version: s.submission.published_in })})`}
                </>
              )}
              {s.local_only > 0 && <> · {t("params.local_only_count", { count: s.local_only })}</>}
            </li>
          ))}
        </ul>
      )}

      <ServiceSearchDefault />
    </section>
  );
}

/** A value computed from the installation's operation data: it is never sent to the hub. */
function LocalOnly() {
  const { t } = useT();
  return (
    <span className="badge" data-testid="local-only">
      {t("params.local_only")}
    </span>
  );
}
