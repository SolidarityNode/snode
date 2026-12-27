import { useCallback, useEffect, useState, type SyntheticEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { API_BASE, ApiError, api, getLayer, unwrap, type Schemas } from "../api/client";
import { useSession } from "../app/session";
import { ChangesetPreview, type PreviewItem } from "../components/ChangesetPreview";
import { ErrorMessage } from "../components/ErrorMessage";
import { ServiceFields } from "../components/ServiceFields";
import { serviceInputs } from "../components/serviceInputs";
import { ServerMessage } from "../components/ServerMessage";
import { label } from "../components/labels";
import { useT } from "../i18n/context";
import { serverText } from "../i18n/server";
import { ChecksList } from "./hub/ChecksList";
import { ProposalsTable } from "./parameters/ProposalsTable";
import { formatDateTime } from "../components/dates";
import { FileInput } from "../components/FileInput";

type Submission = Schemas["SubmissionOut"];
type Summary = Schemas["SubmissionSummaryOut"];
type Check = Parameters<typeof ChecksList>[0]["checks"][number];

function when(lang: string, iso: string | null | undefined): string {
  return formatDateTime(lang, iso);
}

async function uploadDraft(params: Record<string, string>, file: File): Promise<Submission> {
  const response = await fetch(
    `${API_BASE}/submissions/upload?${new URLSearchParams(params).toString()}`,
    {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/octet-stream" },
      body: file,
    },
  );
  const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
  if (!response.ok) {
    throw new ApiError(
      response.status,
      typeof body.detail === "string" ? body.detail : `HTTP ${String(response.status)}`,
    );
  }
  return body as Submission;
}

/** The core municipalities of the active data version (only these can be corrected here). */
function useCore(): string[] {
  const { activeDataVersion: dv } = useSession();
  const area = (dv?.study_area ?? {}) as { core_municipalities?: string[] };
  return area.core_municipalities ?? [];
}

/**
 * Submissions to the hub (analysts and administrators). A submission proposes facility changes,
 * or values of the parameter set (A10), and never changes the active data here (ADR 0014 Part A).
 */
export function SubmissionsPage() {
  const { user } = useSession();
  const { t } = useT();
  if (user?.role === "viewer") return <p>{t("sub.not_for_viewers")}</p>;
  return <SubmissionsList />;
}

function SubmissionsList() {
  const { t, lang } = useT();
  const navigate = useNavigate();
  const core = useCore();
  const [list, setList] = useState<Summary[]>([]);
  const [sync, setSync] = useState<Schemas["SyncStateOut"] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [form, setForm] = useState({
    municipality: "",
    comment: "",
    complete_list: false,
    is_correction: false,
  });
  const municipality = form.municipality || core[0] || "";

  const load = useCallback(() => {
    unwrap(api.GET("/submissions")).then(setList).catch(setError);
    unwrap(api.GET("/submissions/sync")).then(setSync).catch(setError);
  }, []);
  useEffect(load, [load]);

  async function checkNow() {
    setError(null);
    try {
      await unwrap(api.POST("/submissions/sync"));
      window.setTimeout(load, 3000);
    } catch (e) {
      setError(e);
    }
  }

  async function check(e: SyntheticEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const draft = await uploadDraft(
        {
          municipality,
          file_name: file.name,
          comment: form.comment,
          complete_list: String(form.complete_list),
          is_correction: String(form.is_correction),
        },
        file,
      );
      await navigate(`/submissions/${draft.id}`);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="submissions-title">
      <h2 id="submissions-title">{t("sub.title")}</h2>
      <p className="muted">{t("sub.intro")}</p>
      <div data-testid="sync-state">
        {sync?.configured
          ? t("sub.last_check", { when: when(lang, sync.last_sync_at) })
          : t("sub.not_connected")}
        {sync?.last_error && (
          <span className="warning">
            {" "}
            · <ServerMessage text={sync.last_error} />
          </span>
        )}{" "}
        {sync?.sync_enabled && (
          <button type="button" onClick={() => void checkNow()}>
            {t("sub.check_now")}
          </button>
        )}
      </div>
      <ErrorMessage error={error} />

      <form className="subform" onSubmit={(e) => void check(e)} aria-labelledby="new-sub-title">
        <h3 id="new-sub-title">{t("sub.new_file")}</h3>
        <p className="muted">{t("hub.template.personal")}</p>
        <label>
          {t("hub.municipality")}{" "}
          <select
            value={municipality}
            onChange={(e) => {
              setForm({ ...form, municipality: e.target.value });
            }}
          >
            {core.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </label>
        <FileInput
          label={t("hub.import.file")}
          accept=".csv,.xlsx,.gpkg"
          required
          onFile={setFile}
        />
        <label>
          {t("hub.import.comment")}{" "}
          <input
            value={form.comment}
            onChange={(e) => {
              setForm({ ...form, comment: e.target.value });
            }}
          />
        </label>
        <label>
          <input
            type="checkbox"
            checked={form.is_correction}
            onChange={(e) => {
              setForm({ ...form, is_correction: e.target.checked });
            }}
          />{" "}
          {t("hub.import.correction")}
        </label>
        <label>
          <input
            type="checkbox"
            checked={form.complete_list}
            onChange={(e) => {
              setForm({ ...form, complete_list: e.target.checked });
            }}
          />{" "}
          {t("hub.import.complete_list", { municipality })}
        </label>
        <button type="submit" disabled={busy || !file || !municipality}>
          {t("sub.check_locally")}
        </button>
      </form>
      <p>
        <Link to="/submissions/edit">{t("sub.new_form")}</Link>
      </p>

      <div className="table-scroll" tabIndex={0}>
        <table data-testid="submission-list">
          <caption>{t("sub.list")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("sub.created")}</th>
              <th scope="col">{t("hub.municipality")}</th>
              <th scope="col">{t("sub.what")}</th>
              <th scope="col">{t("admin.status")}</th>
              <th scope="col">{t("sub.hub_comment")}</th>
              <th scope="col">{t("sub.package")}</th>
            </tr>
          </thead>
          <tbody>
            {list.map((s) => (
              <tr key={s.id} data-submission={s.id} data-status={s.status}>
                <td>
                  <Link to={`/submissions/${s.id}`}>{when(lang, s.created_at)}</Link>
                  <br />
                  <span className="muted">{s.created_by_name ?? ""}</span>
                </td>
                <td>{s.municipality_id ?? t("sub.whole_area")}</td>
                <td>
                  {s.kind === "parameters"
                    ? t("sub.parameters", {
                        set: s.override_set ?? 0,
                        count: s.parameter_rows ?? 0,
                      })
                    : (s.file_name ?? label(t, "hub.changeset_kind", s.kind))}
                  {s.summary && (
                    <>
                      <br />
                      <span className="muted">
                        {t("sub.counts", {
                          add: s.summary.add ?? 0,
                          update: s.summary.update ?? 0,
                          close: s.summary.close ?? 0,
                        })}
                      </span>
                    </>
                  )}
                </td>
                <td>
                  <span className={`badge badge--sub-${s.status}`}>
                    {label(t, "sub.status", s.status)}
                  </span>
                  {s.status === "sent" && s.last_error && (
                    <>
                      <br />
                      <span className="warning">
                        {t("sub.next_try", { when: when(lang, s.next_attempt_at) })}
                      </span>
                    </>
                  )}
                </td>
                <td>{s.hub_comment ? serverText(t, s.hub_comment) : "—"}</td>
                <td>{s.imported_in ?? s.published_in ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/** One submission: local report, preview, actions, the hub's answer and the history. */
export function SubmissionPage() {
  const { submissionId = "" } = useParams();
  const { t, lang } = useT();
  const { user } = useSession();
  const [sub, setSub] = useState<Submission | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  // Sync switched off (SOLIDARITYNODE_HUB_SYNC=false): Send is not offered, Export is.
  const [syncOff, setSyncOff] = useState(false);
  const path = { params: { path: { submission_id: submissionId } } };
  useEffect(() => {
    unwrap(api.GET("/submissions/sync"))
      .then((s) => {
        setSyncOff(s.configured && !s.sync_enabled);
      })
      .catch(() => undefined);
  }, []);

  const load = useCallback(() => {
    unwrap(
      api.GET("/submissions/{submission_id}", {
        params: { path: { submission_id: submissionId } },
      }),
    )
      .then(setSub)
      .catch(setError);
  }, [submissionId]);
  useEffect(load, [load]);

  async function act(call: () => Promise<Submission>) {
    setBusy(true);
    setError(null);
    try {
      setSub(await call());
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  if (!sub) {
    return (
      <section>
        <ErrorMessage error={error} />
        {!error && <p role="status">{t("common.loading")}</p>}
      </section>
    );
  }
  const entries = (sub.report.entries ?? []) as Check[];
  const errors = sub.errors ?? 0;
  const closing = sub.summary?.close ?? 0;
  const proposals = sub.proposals;
  const empty = sub.items.length === 0 && !proposals;
  const withdrawn = sub.status === "withdrawn";
  const mine = user?.role === "admin" || (user !== null && sub.created_by === user.id);
  const canWithdraw =
    mine &&
    ["draft", "sent", "received", "pending_review"].includes(sub.status) &&
    !sub.withdraw_requested &&
    !sub.withdraw_refused;
  const resolution = new Map(
    (sub.hub_conflicts as { facility_id: string; resolution: string | null }[]).map((c) => [
      c.facility_id,
      c.resolution,
    ]),
  );
  const byRow = new Map(
    (sub.hub_conflicts as { row_no?: number | null; resolution: string | null }[]).map((c) => [
      c.row_no,
      c.resolution,
    ]),
  );
  return (
    <section aria-labelledby="submission-title">
      <p>
        <Link to="/submissions">{t("sub.back")}</Link>
      </p>
      <h2 id="submission-title">
        {proposals
          ? t("sub.parameters_title", { set: sub.override_set ?? 0 })
          : t("sub.one_title", {
              municipality: sub.municipality_id ?? "",
              file: sub.file_name ?? "",
            })}
      </h2>
      <p data-testid="submission-status">
        <span className={`badge badge--sub-${sub.status}`}>
          {label(t, "sub.status", sub.status)}
        </span>
        {sub.published_in && <> · {t("sub.published_in", { version: sub.published_in })}</>}
        {sub.imported_in && <> · {t("sub.imported_in", { version: sub.imported_in })}</>}
        {sub.offline && <> · {t("sub.offline")}</>} ·{" "}
        {t("sub.based_on", { version: sub.base_package_version })} ·{" "}
        {t("sub.pseudonym", { id: sub.submitted_by ?? "—" })}
      </p>
      {sub.hub_comment && (
        <p data-testid="hub-comment">
          {t("sub.hub_said", { comment: serverText(t, sub.hub_comment) })}
        </p>
      )}
      {sub.status === "sent" && sub.last_error && (
        <div className="warning" role="status">
          {t("sub.next_try", { when: when(lang, sub.next_attempt_at) })} ·{" "}
          <ServerMessage text={sub.last_error} />
        </div>
      )}
      <ErrorMessage error={error} />

      {proposals ? (
        <>
          <p>{t("sub.parameters_note")}</p>
          {sub.comment && <p>{t("proposals.comment", { comment: sub.comment })}</p>}
          <ProposalsTable
            proposals={proposals}
            extra={(row) =>
              !withdrawn && byRow.has(row.row_no) ? (
                <p className="conflict" data-testid="conflict-resolution">
                  {t("sub.conflict_resolved", {
                    how: label(t, "hub.resolution", byRow.get(row.row_no) ?? "pending"),
                  })}
                </p>
              ) : null
            }
          />
        </>
      ) : (
        <>
          <h3>{t("sub.local_report")}</h3>
          <p className="muted">{t("sub.local_note")}</p>
          <p data-testid="changeset-summary">
            {t("hub.changeset.summary", {
              add: sub.summary?.add ?? 0,
              update: sub.summary?.update ?? 0,
              close: closing,
              errors,
            })}
          </p>
          <ChecksList checks={entries} testId="validation-report" />
          <h3>{t("hub.preview.title")}</h3>
          <ChangesetPreview
            items={sub.items as unknown as PreviewItem[]}
            extra={(item) =>
              !withdrawn && item.facility_id && resolution.has(item.facility_id) ? (
                <p className="conflict" data-testid="conflict-resolution">
                  {t("sub.conflict_resolved", {
                    how: label(t, "hub.resolution", resolution.get(item.facility_id) ?? "pending"),
                  })}
                </p>
              ) : null
            }
          />
        </>
      )}

      <div className="subform">
        {sub.status === "draft" && sub.complete_list && (
          <label>
            {t("hub.changeset.confirm_close", {
              count: closing,
              municipality: sub.municipality_id ?? "",
            })}{" "}
            <input
              inputMode="numeric"
              value={confirm}
              onChange={(e) => {
                setConfirm(e.target.value);
              }}
            />
          </label>
        )}
        <p className="actions">
          {sub.status === "draft" && !syncOff && !empty && (
            <button
              type="button"
              disabled={busy || errors > 0}
              onClick={() =>
                void act(() =>
                  unwrap(
                    api.POST("/submissions/{submission_id}/send", {
                      ...path,
                      body: { confirm_close: sub.complete_list ? Number(confirm) : null },
                    }),
                  ),
                )
              }
            >
              {t("sub.send")}
            </button>
          )}
          {(sub.status === "draft" || (sub.status === "sent" && sub.offline)) &&
            errors === 0 &&
            !empty && (
              <a
                className="button"
                href={`${API_BASE}/submissions/${sub.id}/export${
                  sub.status === "draft" && sub.complete_list
                    ? `?confirm_close=${encodeURIComponent(confirm)}`
                    : ""
                }`}
                onClick={() => window.setTimeout(load, 1500)}
              >
                {t("sub.export")}
              </a>
            )}
          {canWithdraw && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void act(() => unwrap(api.POST("/submissions/{submission_id}/withdraw", path)))
              }
            >
              {t("sub.withdraw")}
            </button>
          )}
        </p>
        {errors > 0 && sub.status === "draft" && <p className="warning">{t("sub.fix_first")}</p>}
        {errors === 0 && empty && sub.status === "draft" && (
          <p className="warning" data-testid="nothing-to-send">
            {t("sub.nothing_to_send")}
          </p>
        )}
        {syncOff && sub.status === "draft" && (
          <p role="status" data-testid="sync-off">
            {t("sub.sync_off")}
          </p>
        )}
        {sub.withdraw_requested && <p role="status">{t("sub.withdraw_pending")}</p>}
      </div>

      <h3>{t("hub.municipality.history")}</h3>
      <div className="table-scroll" tabIndex={0}>
        <table data-testid="submission-history">
          <caption className="sr-only">{t("hub.municipality.history")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("hub.history.when")}</th>
              <th scope="col">{t("hub.history.from")}</th>
              <th scope="col">{t("hub.history.to")}</th>
              <th scope="col">{t("hub.history.by")}</th>
              <th scope="col">{t("hub.history.note")}</th>
            </tr>
          </thead>
          <tbody>
            {sub.events.map((e) => (
              <tr key={`${e.at}-${e.to_status}`}>
                <td>{when(lang, e.at)}</td>
                <td>{label(t, "sub.status", e.from_status)}</td>
                <td>{label(t, "sub.status", e.to_status)}</td>
                <td>
                  {e.by_user ??
                    (e.by_hub === "hub"
                      ? t("sub.by_hub_system")
                      : e.by_hub
                        ? t("sub.by_hub", { who: e.by_hub })
                        : "—")}
                </td>
                <td>{e.note ? serverText(t, e.note) : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const EDIT_FIELDS = [
  "name",
  "facility_type",
  "operating_hours",
  "public_phone",
  "public_email",
  "notes",
] as const;

/** Propose a change to one facility of the active data with a form (a draft submission). */
export function SubmissionEditPage() {
  const { t } = useT();
  const navigate = useNavigate();
  const { activeDataVersion: dv } = useSession();
  const core = useCore();
  const [facilities, setFacilities] = useState<
    { id: string; name: string; municipality: string }[]
  >([]);
  const [facilityId, setFacilityId] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [service, setService] = useState<Record<string, string>>({});
  const [close, setClose] = useState(false);
  const [comment, setComment] = useState("");
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!dv) return;
    getLayer(dv.id, "facilities")
      .then((fc) => {
        setFacilities(
          fc.features
            .filter(
              (f) => !f.properties?.closed && core.includes(String(f.properties?.municipality_id)),
            )
            .map((f) => ({
              id: String(f.id),
              name: String(f.properties?.name ?? ""),
              municipality: String(f.properties?.municipality_id ?? ""),
            })),
        );
      })
      .catch(setError);
  }, [dv, core]);

  const chosen = facilities.find((f) => f.id === facilityId);

  async function submit(e: SyntheticEvent) {
    e.preventDefault();
    setError(null);
    try {
      const filled = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== ""));
      const draft = await unwrap(
        api.POST("/submissions/edits", {
          body: {
            municipality_id: chosen?.municipality ?? core[0] ?? "",
            facility_id: facilityId || null,
            close,
            comment,
            values: filled,
            services: service.service_id ? [serviceInputs(service)] : [],
          },
        }),
      );
      await navigate(`/submissions/${draft.id}`);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <section aria-labelledby="edit-sub-title">
      <p>
        <Link to="/submissions">{t("sub.back")}</Link>
      </p>
      <h2 id="edit-sub-title">{t("sub.new_form")}</h2>
      <p className="muted">{t("sub.form_note")}</p>
      <ErrorMessage error={error} />
      <form className="subform" onSubmit={(e) => void submit(e)}>
        <label>
          {t("hub.facility")}{" "}
          <select
            value={facilityId}
            required
            onChange={(e) => {
              setFacilityId(e.target.value);
            }}
          >
            <option value="">—</option>
            {facilities.map((f) => (
              <option key={f.id} value={f.id}>
                {f.id} · {f.name}
              </option>
            ))}
          </select>
        </label>
        {EDIT_FIELDS.map((k) => (
          <label key={k}>
            {label(t, "hub.field", k)}{" "}
            <input
              value={values[k] ?? ""}
              placeholder={t("sub.keep")}
              onChange={(e) => {
                setValues({ ...values, [k]: e.target.value });
              }}
            />
          </label>
        ))}
        <fieldset>
          <legend>{t("hub.facility.service_change")}</legend>
          <ServiceFields values={service} onChange={setService} />
        </fieldset>
        <label>
          <input
            type="checkbox"
            checked={close}
            onChange={(e) => {
              setClose(e.target.checked);
            }}
          />{" "}
          {t("hub.facility.close")}
        </label>
        <label>
          {t("hub.changeset.comment")}{" "}
          <input
            value={comment}
            onChange={(e) => {
              setComment(e.target.value);
            }}
          />
        </label>
        <button type="submit" disabled={!facilityId}>
          {t("sub.check_locally")}
        </button>
      </form>
    </section>
  );
}
