import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";

import { unwrap } from "../../api/client";
import { hubApi, type HubSchemas } from "../../api/hub";
import { useSession } from "../../app/session";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDateTime } from "../../components/dates";
import { label } from "../../components/labels";
import { useT } from "../../i18n/context";
import { serverText } from "../../i18n/server";
import { ProposalsTable, ValueText, type ProposalRow } from "../parameters/ProposalsTable";

type Submission = HubSchemas["ParameterSubmissionOut"];
type Resolution = "municipality" | "hub";

/**
 * Review of a submission of parameter overrides (ADR 0014 A10; #122): the package's value next
 * to the proposed one, and the administrator's decision. Approving makes the values defaults of
 * the study area's next package; the municipality's own values are never changed from here.
 */
export function HubParameterSubmissionPage() {
  const { submissionId = "" } = useParams();
  const { t, lang } = useT();
  const { user } = useSession();
  const [sub, setSub] = useState<Submission | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [resolutions, setResolutions] = useState<Record<string, Resolution>>({});
  const path = { params: { path: { parameter_submission_id: Number(submissionId) } } };

  useEffect(() => {
    unwrap(
      hubApi.GET("/hub/parameter-submissions/{parameter_submission_id}", {
        params: { path: { parameter_submission_id: Number(submissionId) } },
      }),
    )
      .then(setSub)
      .catch(setError);
  }, [submissionId]);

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
  const pending = sub.status === "pending";
  const isAdmin = user?.role === "admin";
  const conflicts = sub.proposals.rows.filter((r) => r.conflict);
  const unresolved = conflicts.some((r) => !resolutions[String(r.row_no)]);
  const allKept =
    sub.proposals.rows.every((r) => resolutions[String(r.row_no)] === "hub") && !unresolved;
  const info = new Map(sub.proposals.parameters.map((p) => [p.code, p]));

  const conflictBox = (row: ProposalRow) =>
    row.conflict ? (
      <div className="conflict" data-testid="conflict">
        <p>
          <strong>{t("hub.conflict.title")}.</strong> {t("hub.conflict.in_hub")}:{" "}
          <ValueText
            kind={row.kind}
            row={row.hub_row ?? null}
            range={row.hub_range}
            info={info.get(row.row.parameter ?? "")}
            none={t("proposals.not_in_hub")}
          />
        </p>
        {pending && isAdmin ? (
          <fieldset>
            <legend>{t("hub.conflict.choose")}</legend>
            {(["municipality", "hub"] as const).map((choice) => (
              <label key={choice}>
                <input
                  type="radio"
                  name={`conflict-${String(row.row_no)}`}
                  checked={resolutions[String(row.row_no)] === choice}
                  onChange={() => {
                    setResolutions({ ...resolutions, [String(row.row_no)]: choice });
                  }}
                />{" "}
                {label(t, "hub.resolution", choice)}
              </label>
            ))}
          </fieldset>
        ) : (
          row.resolution && <p>{label(t, "hub.resolution", row.resolution)}</p>
        )}
      </div>
    ) : null;

  return (
    <section aria-labelledby="proposal-title">
      <p>
        <Link to="/installations">{t("proposals.back")}</Link>
      </p>
      <h2 id="proposal-title">
        {t("proposals.title", { id: sub.id, installation: sub.installation_name })}
      </h2>
      <p data-testid="proposal-status">
        {label(t, "hub.changeset_status", sub.status)} ·{" "}
        {t("proposals.study_area", { id: sub.study_area_id })} ·{" "}
        {t("hub.changeset.based_on", { version: sub.base_package_version })} ·{" "}
        {t("proposals.by", { user: sub.submitted_by, role: label(t, "role", sub.submitter_role) })}
        {sub.offline && <> · {t("hub.changeset.offline")}</>}
      </p>
      {sub.comment && <p>{t("proposals.comment", { comment: sub.comment })}</p>}
      {pending && conflicts.length > 0 && (
        <p className="warning" role="note" data-testid="conflict-note">
          {t("hub.conflict.note", { count: conflicts.length })}
        </p>
      )}
      <ProposalsTable proposals={sub.proposals} extra={conflictBox} />

      <ErrorMessage error={error} />
      {sub.review_started_at && (
        <p data-testid="review-started">
          {t("hub.review.started", {
            user: sub.review_started_by_name ?? "—",
            when: formatDateTime(lang, sub.review_started_at),
          })}
        </p>
      )}
      {pending && isAdmin && !sub.review_started_at && (
        <div className="subform" data-testid="start-review">
          <p>{t("hub.review.note")}</p>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void act(() =>
                unwrap(
                  hubApi.POST("/hub/parameter-submissions/{parameter_submission_id}/review", path),
                ),
              )
            }
          >
            {t("hub.review.start")}
          </button>
        </div>
      )}
      {pending && isAdmin && sub.review_started_at && (
        <div className="subform">
          <p>{t("proposals.approve_note")}</p>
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
              disabled={busy || unresolved || allKept}
              onClick={() =>
                void act(() =>
                  unwrap(
                    hubApi.POST("/hub/parameter-submissions/{parameter_submission_id}/approve", {
                      ...path,
                      body: { comment, resolutions },
                    }),
                  ),
                )
              }
            >
              {t("hub.changeset.approve")}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void act(() =>
                  unwrap(
                    hubApi.POST("/hub/parameter-submissions/{parameter_submission_id}/reject", {
                      ...path,
                      body: { comment },
                    }),
                  ),
                )
              }
            >
              {t("hub.changeset.reject")}
            </button>
          </p>
          {unresolved && <p className="warning">{t("hub.conflict.resolve_first")}</p>}
          {allKept && <p className="warning">{t("proposals.all_kept")}</p>}
        </div>
      )}
      {pending && !isAdmin && <p className="muted">{t("hub.changeset.waits_for_admin")}</p>}
      {!pending && (
        <p data-testid="proposal-decision">
          {sub.decided_by_name &&
            t("hub.changeset.decided", {
              status: label(t, "hub.changeset_status", sub.status),
              user: sub.decided_by_name,
            })}
          {sub.decided_by_name && sub.decision_comment && " · "}
          {sub.decision_comment && serverText(t, sub.decision_comment)}
        </p>
      )}
      {sub.adopted_version != null && (
        <p data-testid="proposal-adopted">
          {t("proposals.adopted", { version: sub.adopted_version, area: sub.study_area_id })}
        </p>
      )}
    </section>
  );
}
