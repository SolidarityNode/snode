import { useState } from "react";

import { unwrap } from "../../api/client";
import { hubApi, hubUrl, type Changeset, type Check } from "../../api/hub";
import { useSession } from "../../app/session";
import { ErrorMessage } from "../../components/ErrorMessage";
import { label } from "../../components/labels";
import { useT } from "../../i18n/context";
import { ChangesetPreview, type PreviewItem } from "../../components/ChangesetPreview";
import { fieldValue } from "../../components/changesetFields";
import { serverText } from "../../i18n/server";
import { municipalityLabel } from "./municipality";
import { ChecksList } from "./ChecksList";
import { NetworkCheck } from "./NetworkCheck";
import { formatDateTime } from "../../components/dates";

/**
 * A changeset: its validation report and the preview of changes (added, updated with a
 * field-level diff, closed), with approve and reject for administrators.
 */
export function ChangesetView({
  changeset,
  onChange,
}: {
  changeset: Changeset;
  onChange: (cs: Changeset) => void;
}) {
  const { t, lang } = useT();
  const { user } = useSession();
  const [comment, setComment] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [resolutions, setResolutions] = useState<Record<string, "municipality" | "hub">>({});
  // A withdrawn changeset has nothing left to decide: no conflict box (UAT 02, A7).
  const withdrawn = changeset.status === "withdrawn";
  const munLabel = municipalityLabel(changeset.municipality_id, changeset.municipality_name);
  const conflicts = withdrawn ? [] : changeset.items.filter((i) => i.conflict);
  const unresolved = conflicts.some((i) => !resolutions[String(i.item_no)]);
  const summary = changeset.summary ?? { add: 0, update: 0, close: 0 };
  const entries = (changeset.report.entries ?? []) as Check[];
  const errors = changeset.errors ?? 0;
  const pending = changeset.status === "pending";
  const isAdmin = user?.role === "admin";
  const closing = summary.close ?? 0;
  const edge = changeset.kind === "edge";
  // A municipal submission is decided only after Start review; reading it does not start it, so
  // the municipality can still withdraw it until then (ADR 0014 A4).
  const awaitingReview = changeset.kind === "submission" && !changeset.review_started_at;

  async function startReview() {
    setBusy(true);
    setError(null);
    try {
      onChange(
        await unwrap(
          hubApi.POST("/hub/changesets/{changeset_id}/review", {
            params: { path: { changeset_id: changeset.id } },
          }),
        ),
      );
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function decide(kind: "approve" | "reject") {
    setBusy(true);
    setError(null);
    try {
      const path = { params: { path: { changeset_id: changeset.id } } };
      const next =
        kind === "approve"
          ? await unwrap(
              hubApi.POST("/hub/changesets/{changeset_id}/approve", {
                ...path,
                body: {
                  comment,
                  confirm_close: changeset.complete_list ? Number(confirm) : null,
                  resolutions,
                },
              }),
            )
          : await unwrap(
              hubApi.POST("/hub/changesets/{changeset_id}/reject", { ...path, body: { comment } }),
            );
      onChange(next);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className="panel"
      aria-labelledby={`cs-${String(changeset.id)}`}
      data-testid="changeset"
    >
      <h3 id={`cs-${String(changeset.id)}`}>
        {t("hub.changeset.title", { id: changeset.id, municipality: munLabel })}
      </h3>
      <p data-testid="changeset-status">
        {label(t, "hub.changeset_status", changeset.status)} ·{" "}
        {label(t, "hub.changeset_kind", changeset.kind)}
        {!edge && <> · {changeset.file_name ?? ""}</>}
        {changeset.kind !== "submission" && (
          <> · {t("hub.changeset.by", { user: changeset.created_by_name ?? "—" })}</>
        )}
        {changeset.is_correction && <> · {t("hub.changeset.correction")}</>}
      </p>
      <p data-testid="changeset-source">
        {t("hub.changeset.source", {
          source: serverText(t, changeset.source, { [changeset.municipality_id]: munLabel }),
        })}
        {changeset.offline && <> · {t("hub.changeset.offline")}</>}
        {changeset.base_package_version && (
          <> · {t("hub.changeset.based_on", { version: changeset.base_package_version })}</>
        )}
      </p>
      {conflicts.length > 0 && (
        <p className={pending ? "warning" : undefined} role="note" data-testid="conflict-note">
          {t(pending ? "hub.conflict.note" : "hub.conflict.note_decided", {
            count: conflicts.length,
          })}
        </p>
      )}
      <p data-testid="changeset-summary">
        {t("hub.changeset.summary", {
          add: summary.add ?? 0,
          update: summary.update ?? 0,
          close: closing,
          errors,
        })}
      </p>

      <h4>{t("hub.report.title")}</h4>
      <p>
        <a href={hubUrl(`/hub/changesets/${String(changeset.id)}/report`, { format: "csv" })}>
          {t("hub.report.csv")}
        </a>{" "}
        ·{" "}
        <a href={hubUrl(`/hub/changesets/${String(changeset.id)}/report`, { format: "xlsx" })}>
          {t("hub.report.xlsx")}
        </a>
      </p>
      <ChecksList checks={entries} testId="validation-report" />

      <h4>{t("hub.preview.title")}</h4>
      <ChangesetPreview
        items={changeset.items}
        facilityLink={(id) => `/facilities/${id}`}
        edgeLink={(id) =>
          `/onboarding/${changeset.municipality_id}/edges?edge=${encodeURIComponent(id)}`
        }
        extra={(item) =>
          item.conflict && !withdrawn ? (
            <ConflictBox
              item={item}
              editable={pending && isAdmin}
              value={resolutions[String(item.item_no)]}
              onChange={(v) => {
                setResolutions({ ...resolutions, [String(item.item_no)]: v });
              }}
            />
          ) : null
        }
      />

      <ErrorMessage error={error} />
      {changeset.kind === "submission" && changeset.review_started_at && (
        <p data-testid="review-started">
          {t("hub.review.started", {
            user: changeset.review_started_by_name ?? "—",
            when: formatDateTime(lang, changeset.review_started_at),
          })}
        </p>
      )}
      {pending && isAdmin && awaitingReview && (
        <div className="subform" data-testid="start-review">
          <p>{t("hub.review.note")}</p>
          <button type="button" disabled={busy} onClick={() => void startReview()}>
            {t("hub.review.start")}
          </button>
        </div>
      )}
      {pending && isAdmin && !awaitingReview && (
        <div className="subform">
          {changeset.complete_list && (
            <label>
              {t("hub.changeset.confirm_close", {
                count: closing,
                municipality: munLabel,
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
          <label>
            {t("hub.changeset.comment")}{" "}
            <input
              value={comment}
              onChange={(e) => {
                setComment(e.target.value);
              }}
            />
          </label>
          <p className="actions">
            <button
              type="button"
              disabled={busy || errors > 0 || unresolved}
              onClick={() => void decide("approve")}
            >
              {t("hub.changeset.approve")}
            </button>
            <button type="button" disabled={busy} onClick={() => void decide("reject")}>
              {t("hub.changeset.reject")}
            </button>
          </p>
          {errors > 0 && (
            <p className="warning">
              {t(edge ? "hub.edge.fix_errors" : "hub.changeset.fix_errors")}
            </p>
          )}
          {unresolved && <p className="warning">{t("hub.conflict.resolve_first")}</p>}
        </div>
      )}
      {pending && !isAdmin && <p className="muted">{t("hub.changeset.waits_for_admin")}</p>}
      {!pending && changeset.decided_by_name && (
        <p>
          {t("hub.changeset.decided", {
            status: label(t, "hub.changeset_status", changeset.status),
            user: changeset.decided_by_name,
          })}
          {changeset.decision_comment ? ` · ${changeset.decision_comment}` : ""}
        </p>
      )}
      {changeset.network_check && (
        <NetworkCheck
          key={changeset.network_check.id}
          check={changeset.network_check}
          heading="h4"
        />
      )}
    </section>
  );
}

/** A conflict: the facility in the municipality's package, in the hub now, and proposed. */
function ConflictBox({
  item,
  editable,
  value,
  onChange,
}: {
  item: PreviewItem;
  editable: boolean;
  value: "municipality" | "hub" | undefined;
  onChange: (v: "municipality" | "hub") => void;
}) {
  const { t } = useT();
  const conflict = item.conflict as {
    fields: string[];
    municipality: Record<string, unknown>;
    hub: Record<string, unknown>;
    proposed: Record<string, unknown>;
  };
  const name = `conflict-${String(item.item_no)}`;
  return (
    <div className="conflict" data-testid="conflict">
      <p>
        <strong>{t("hub.conflict.title")}</strong>
      </p>
      <div className="table-scroll" tabIndex={0}>
        <table>
          <caption className="sr-only">{t("hub.conflict.title")}</caption>
          <thead>
            <tr>
              <th scope="col">{t("hub.conflict.field")}</th>
              <th scope="col">{t("hub.conflict.in_package")}</th>
              <th scope="col">{t("hub.conflict.in_hub")}</th>
              <th scope="col">{t("hub.conflict.proposed")}</th>
            </tr>
          </thead>
          <tbody>
            {conflict.fields.map((f) => (
              <tr key={f}>
                <th scope="row">
                  <code>{f}</code>
                </th>
                <td>{fieldValue(conflict.municipality, f)}</td>
                <td>{fieldValue(conflict.hub, f)}</td>
                <td>{fieldValue(conflict.proposed, f)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable ? (
        <fieldset>
          <legend>{t("hub.conflict.choose")}</legend>
          {(["municipality", "hub"] as const).map((choice) => (
            <label key={choice}>
              <input
                type="radio"
                name={name}
                checked={value === choice}
                onChange={() => {
                  onChange(choice);
                }}
              />{" "}
              {label(t, "hub.resolution", choice)}
            </label>
          ))}
        </fieldset>
      ) : (
        item.resolution && <p>{label(t, "hub.resolution", item.resolution)}</p>
      )}
    </div>
  );
}
