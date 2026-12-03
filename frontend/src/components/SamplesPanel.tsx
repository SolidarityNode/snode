import { useEffect, useState } from "react";

import { api, exportUrl, unwrap, type Schemas } from "../api/client";
import { formatDate } from "./dates";
import { ErrorMessage } from "./ErrorMessage";
import { useT } from "../i18n/context";

type Run = Schemas["RunOut"];

/**
 * The samples of a run (ADR 0017, "Retention of samples"): their download, when they expire,
 * and, once deleted, a locked download whose notice offers "Recompute samples" to every role.
 */
export function SamplesPanel({ run, onChange }: { run: Run; onChange: (run: Run) => void }) {
  const { t, lang } = useT();
  const [notice, setNotice] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const state = run.samples_state;
  const days = String(run.samples_retention_days);

  // Follow a recompute until it ends.
  useEffect(() => {
    if (state !== "recomputing") return;
    const timer = window.setTimeout(() => {
      unwrap(api.GET("/runs/{run_id}", { params: { path: { run_id: run.id } } }))
        .then(onChange)
        .catch(setError);
    }, 1500);
    return () => {
      window.clearTimeout(timer);
    };
  }, [state, run, onChange]);

  if (state === "none") return null;

  async function recompute() {
    setBusy(true);
    try {
      onChange(
        await unwrap(
          api.POST("/runs/{run_id}/samples/recompute", { params: { path: { run_id: run.id } } }),
        ),
      );
      setNotice(false);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const tooltip = t("run.samples_tooltip", { days });
  return (
    <div className="samples" data-testid="samples">
      <p className="actions">
        {state === "available" ? (
          <a className="button" href={exportUrl(run.id, "csv", true)} download>
            {t("run.samples_download")}
          </a>
        ) : (
          <button
            type="button"
            className="button button--locked"
            aria-disabled="true"
            onClick={() => {
              setNotice(true);
            }}
          >
            <span aria-hidden="true">🔒 </span>
            {t("run.samples_download")}
          </button>
        )}{" "}
        <span className="muted" title={tooltip} data-testid="samples-expiry">
          {state === "available" &&
            (run.samples_keep
              ? t("run.samples_kept")
              : t("run.samples_until", { date: formatDate(lang, run.samples_expires_at) }))}
          {state === "deleted" &&
            t("run.samples_deleted", { date: formatDate(lang, run.samples_deleted_at) })}
          {state === "recomputing" && t("run.samples_recomputing")}
          <span className="sr-only"> {tooltip}</span>
        </span>
      </p>
      {notice && state === "deleted" && (
        <div className="banner banner--warning" role="alert" data-testid="samples-notice">
          <p>
            {t("run.samples_deleted_notice", {
              date: formatDate(lang, run.samples_deleted_at),
              days,
            })}
          </p>
          <button type="button" disabled={busy} onClick={() => void recompute()}>
            {t("run.samples_recompute")}
          </button>
        </div>
      )}
      <ErrorMessage error={error} />
    </div>
  );
}
