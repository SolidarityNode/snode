import { useCallback, useEffect, useState, type SyntheticEvent } from "react";

import { unwrap } from "../../api/client";
import { hubApi, type HubSchemas, type StudyArea } from "../../api/hub";
import { ErrorMessage } from "../../components/ErrorMessage";
import { FileInput } from "../../components/FileInput";
import { formatDateTime } from "../../components/dates";
import { useT } from "../../i18n/context";
import { serverText } from "../../i18n/server";
import { BaseStepWarning } from "./BaseStepWarning";
import { limitFallback, limitText } from "./bufferLimit";

type ParameterSet = HubSchemas["ParameterSetOut"];
type Check = HubSchemas["ParameterCheckOut"];
type Changes = HubSchemas["ParameterChangesOut"];
type Missing = HubSchemas["MissingIdOut"];

const EMPTY_SOURCE = { name: "", version: "", licence: "", attribution: "" };

/** "facility F2" / "area M-X": what a row names that the package does not hold. */
function MissingIds({ missing }: { missing: Missing[] }) {
  const { t } = useT();
  return (
    <>
      {missing
        .map((m) =>
          t(
            m.column === "facility_id" ? "hub.params.missing_facility" : "hub.params.missing_area",
            {
              id: m.id,
            },
          ),
        )
        .join(", ")}
    </>
  );
}

/** Rows added, removed and changed, one list each (technical row names, as in the file). */
function ChangeList({ changes }: { changes: Changes }) {
  const { t } = useT();
  const parts = [
    ["hub.params.added", changes.added],
    ["hub.params.removed", changes.removed],
    ["hub.params.changed", changes.changed],
  ] as const;
  const none =
    changes.added.length + changes.removed.length + changes.changed.length === 0 &&
    !changes.source_changed;
  return (
    <ul className="changelog">
      {none && <li>{t("hub.params.no_row_changes")}</li>}
      {parts.map(([key, rows]) =>
        rows.length > 0 ? (
          <li key={key}>
            {t(key, { count: rows.length })}: <code>{rows.join("; ")}</code>
          </li>
        ) : null,
      )}
      {changes.source_changed && <li>{t("hub.params.source_changed")}</li>}
    </ul>
  );
}

/**
 * Parameter set of a study area (ADR 0021; #121): the version the next package carries, its
 * changes since the last package, rows left out, the versions, and the upload form for
 * administrators. An upload is checked first; rows naming a facility or area the package does
 * not hold are listed with a checkbox to keep them.
 */
export function HubParameterSet({
  area,
  isAdmin,
  onSaved,
}: {
  area: StudyArea;
  isAdmin: boolean;
  onSaved: () => void;
}) {
  const { t, lang } = useT();
  const [sets, setSets] = useState<ParameterSet[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [values, setValues] = useState<File | null>(null);
  const [services, setServices] = useState<File | null>(null);
  const [source, setSource] = useState(EMPTY_SOURCE);
  const [comment, setComment] = useState("");
  const [check, setCheck] = useState<Check | null>(null);
  const [keep, setKeep] = useState<number[]>([]);
  const [formKey, setFormKey] = useState(0);
  const path = { params: { path: { study_area_id: area.id } } };

  const load = useCallback(() => {
    unwrap(
      hubApi.GET("/hub/study-areas/{study_area_id}/parameter-sets", {
        params: { path: { study_area_id: area.id } },
      }),
    )
      .then(setSets)
      .catch(setError);
  }, [area.id]);
  useEffect(load, [load]);

  async function body() {
    return {
      values_csv: values ? await values.text() : "",
      services_csv: services ? await services.text() : "",
      source,
      keep_lines: keep,
      comment,
    };
  }

  async function runCheck(e: SyntheticEvent) {
    e.preventDefault();
    setError(null);
    setCheck(null);
    setKeep([]);
    try {
      const result = await unwrap(
        hubApi.POST("/hub/study-areas/{study_area_id}/parameter-sets/check", {
          ...path,
          body: await body(),
        }),
      );
      setCheck(result);
    } catch (err) {
      setError(err);
    }
  }

  async function save() {
    setError(null);
    try {
      await unwrap(
        hubApi.POST("/hub/study-areas/{study_area_id}/parameter-sets", {
          ...path,
          body: await body(),
        }),
      );
      setCheck(null);
      setKeep([]);
      setValues(null);
      setServices(null);
      setSource(EMPTY_SOURCE);
      setComment("");
      setFormKey((k) => k + 1);
      load();
      onSaved();
    } catch (err) {
      setError(err);
    }
  }

  const latest = sets[0];
  const pending = area.pending;
  const leftOut = pending.parameters_left_out ?? [];
  return (
    <section
      className="subpanel"
      aria-labelledby={`params-${area.id}`}
      data-testid={`parameter-set-${area.id}`}
    >
      <h4 id={`params-${area.id}`}>{t("hub.params.title")}</h4>
      {latest ? (
        <p data-testid="parameter-set-latest">
          {t("hub.params.latest", {
            version: latest.version,
            source: latest.source.name,
            values: latest.summary.values,
            services: latest.summary.services,
            placeholders: latest.summary.placeholders,
          })}
        </p>
      ) : (
        <p>{t("hub.params.none")}</p>
      )}
      {pending.parameters && (
        <div data-testid="parameter-set-pending">
          <p>
            {pending.parameters.previous_version == null
              ? t("hub.params.next_first", { version: pending.parameters.version })
              : t("hub.params.next", {
                  version: pending.parameters.version,
                  previous: pending.parameters.previous_version,
                })}
          </p>
          <ChangeList changes={pending.parameters} />
        </div>
      )}
      {pending.buffer_limit &&
        pending.buffer_limit_previous_min != null &&
        pending.buffer_limit_previous_min !== pending.buffer_limit.limit_min && (
          <p data-testid="buffer-limit-pending">
            {t("hub.params.limit_next", {
              limit: limitText(t, pending.buffer_limit),
              previous: pending.buffer_limit_previous_min,
            })}
          </p>
        )}
      {pending.buffer_limit?.fallback && (
        <p data-testid="buffer-limit-fallback">{limitFallback(t, pending.buffer_limit)}</p>
      )}
      {leftOut.length > 0 && (
        <div data-testid="parameter-set-left-out">
          <p>{t("hub.params.left_out", { count: leftOut.length })}</p>
          <ul>
            {leftOut.map((r) => (
              <li key={r.row}>
                <code>{r.row}</code>: <MissingIds missing={r.missing} />
              </li>
            ))}
          </ul>
        </div>
      )}
      {sets.length > 0 && (
        <details>
          <summary>{t("hub.params.versions")}</summary>
          <ul>
            {sets.map((s) => (
              <li key={s.id}>
                <strong>{t("hub.params.version", { version: s.version })}</strong> ·{" "}
                {formatDateTime(lang, s.uploaded_at)}
                {s.uploaded_by_name ? ` · ${s.uploaded_by_name}` : ""} · {s.source.name}{" "}
                {s.source.version}
                {(s.adopted_sources ?? []).map((a) => ` + ${a.name} ${a.version}`).join("")}
                {s.comment && <> · {serverText(t, s.comment)}</>}
                {s.changes && <ChangeList changes={s.changes} />}
              </li>
            ))}
          </ul>
        </details>
      )}
      <ErrorMessage error={error} />
      {isAdmin && (
        <form
          key={formKey}
          className="subform"
          onSubmit={(e) => void runCheck(e)}
          aria-label={t("hub.params.upload")}
        >
          <p className="muted">{t("hub.params.upload_intro")}</p>
          <FileInput
            label={t("hub.params.values_file")}
            accept=".csv,text/csv"
            required
            onFile={(f) => {
              setValues(f);
              setCheck(null);
            }}
          />
          <FileInput
            label={t("hub.params.services_file")}
            accept=".csv,text/csv"
            required
            onFile={(f) => {
              setServices(f);
              setCheck(null);
            }}
          />
          <fieldset>
            <legend>{t("hub.params.source")}</legend>
            {(["name", "version", "licence", "attribution"] as const).map((field) => (
              <label key={field}>
                {t(`hub.params.source_${field}`)}{" "}
                <input
                  required
                  value={source[field]}
                  onChange={(e) => {
                    setSource({ ...source, [field]: e.target.value });
                    setCheck(null);
                  }}
                />
              </label>
            ))}
          </fieldset>
          <label>
            {t("hub.params.comment")}{" "}
            <input
              value={comment}
              onChange={(e) => {
                setComment(e.target.value);
              }}
            />
          </label>
          <button type="submit">{t("hub.params.check")}</button>
          {check && (
            <div data-testid="parameter-check">
              <p>
                {t("hub.params.checked", {
                  values: check.summary.values,
                  services: check.summary.services,
                  placeholders: check.summary.placeholders,
                })}
              </p>
              {check.buffer_limit && (
                <p data-testid="buffer-limit-check">
                  {t("hub.params.limit_with_set", { limit: limitText(t, check.buffer_limit) })}{" "}
                  {limitFallback(t, check.buffer_limit)}
                </p>
              )}
              <BaseStepWarning limit={check.buffer_limit} below={check.base_steps_below} />
              {check.unmatched.length > 0 && (
                <fieldset data-testid="parameter-unmatched">
                  <legend>{t("hub.params.unmatched", { count: check.unmatched.length })}</legend>
                  <p className="muted">{t("hub.params.unmatched_help")}</p>
                  {check.unmatched.map((u) => (
                    <label key={u.line}>
                      <input
                        type="checkbox"
                        checked={keep.includes(u.line)}
                        onChange={(e) => {
                          setKeep(
                            e.target.checked
                              ? [...keep, u.line]
                              : keep.filter((line) => line !== u.line),
                          );
                        }}
                      />{" "}
                      {t("hub.params.keep_row", { line: u.line })} <code>{u.row}</code> (
                      <MissingIds missing={u.missing} />)
                    </label>
                  ))}
                </fieldset>
              )}
              {check.changes && (
                <>
                  <p>{t("hub.params.changes_since", { version: check.latest_version ?? 0 })}</p>
                  <ChangeList changes={check.changes} />
                </>
              )}
              <button type="button" onClick={() => void save()}>
                {t("hub.params.save", { version: (check.latest_version ?? 0) + 1 })}
              </button>
            </div>
          )}
        </form>
      )}
    </section>
  );
}
