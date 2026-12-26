"""Previews: the calculation of a run for changes that are not saved (ADR 0017; #157).

A preview answers "what would a run of these changes give?" from the scenario editor. It uses the
same model, data, parameter set, seed and draws as a run (:func:`~.runs.run_inputs`,
:func:`~.runs.model_output`, :func:`~.runs.summary_rows`), so its summary values equal those of
the run. It is **not** a run: there is no row in ``runs`` or ``scenario_versions``, so no list,
export, comparison or lookup of runs can find it.

Everything about a preview is one row of ``jobs`` (kind ``preview``, ADR 0006): the changes and
settings in ``payload`` and, when it finishes, the summary values in ``payload['results']``. The
draws are never stored. Deleting the row therefore deletes the preview, at any moment:

* a new preview from the same editor replaces the one before, and the owner can delete it; a
  worker that is computing it notices at its next progress step and stops;
* one that nobody reads for :data:`PREVIEW_KEEP` is deleted by the worker's periodic check.
  ``heartbeat_at`` is the lease: renewed by the worker while it runs, and by its owner's reads
  before and after. So a preview interrupted by a dead worker is deleted too.

A preview belongs to who started it. Nobody else can read it, administrators included.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from solidaritynode_core.model import get_registry
from sqlalchemy import Engine, RowMapping, select, text
from sqlalchemy.orm import Session

from solidaritynode_backend.config import Settings
from solidaritynode_backend.jobs import JobCancelledError, JobContext, PostgresJobRunner
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import DataVersion, Job, Run
from solidaritynode_backend.schemas.scenario import ScenarioBody
from solidaritynode_backend.services.runs import (
    BASELINE_MODEL_ID,
    indicator_rows,
    model_output,
    run_inputs,
    summary_rows,
    warned_units,
)
from solidaritynode_backend.services.samples import as_stored
from solidaritynode_backend.services.study_area import load_study_area

__all__ = [
    "PREVIEW_CHECK_SECONDS",
    "PREVIEW_JOB_KIND",
    "PREVIEW_KEEP",
    "create_preview",
    "current_situation_run",
    "delete_preview",
    "execute_preview",
    "expire_previews",
    "preview_results",
    "read_preview",
]

PREVIEW_JOB_KIND = "preview"
PREVIEW_KEEP = timedelta(minutes=15)
"""A preview that nobody has read for this long is deleted (ADR 0017)."""
PREVIEW_CHECK_SECONDS = 60.0
"""How often the worker looks for such previews."""

log = logging.getLogger("solidaritynode.previews")

# A preview whose lease ended is gone for its reader, also before the worker deletes it.
_LEASED = "coalesce(heartbeat_at, created_at) >= now() - :keep"
_OWNED = "id = :id AND kind = 'preview' AND payload->>'owner_id' = :owner"


def _owned(preview_id: uuid.UUID, owner_id: int) -> dict[str, Any]:
    return {"id": preview_id, "owner": str(owner_id), "keep": PREVIEW_KEEP}


def create_preview(
    db: Session,
    settings: Settings,
    body: ScenarioBody,
    data_version: DataVersion,
    *,
    owner_id: int,
    editor_id: uuid.UUID,
    seed: int | None,
    config: Mapping[str, Any],
) -> uuid.UUID:
    """Queue a preview in place of the owner's earlier one from the same editor (caller commits).

    Raises:
        RunInputError: For the reasons a run is refused; the earlier preview then stays.
    """
    inputs = run_inputs(db, settings, body, data_version, seed=seed, config=config)
    same_editor = {"owner": str(owner_id), "editor": str(editor_id)}
    # Two requests from one editor at the same time follow each other, so only one preview stays.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended('preview ' || :owner || :editor, 0))"),
        same_editor,
    )
    db.execute(
        text(
            "DELETE FROM jobs WHERE kind = 'preview' AND payload->>'owner_id' = :owner "
            "AND payload->>'editor_id' = :editor"
        ),
        same_editor,
    )
    job_id = PostgresJobRunner(db).submit(
        PREVIEW_JOB_KIND,
        {
            "owner_id": owner_id,
            "editor_id": str(editor_id),
            "body": body.model_dump(mode="json"),
            "data_version_id": data_version.id,
            "package_id": data_version.package_id,
            "package_version": data_version.version,
            "code_version": settings.git_commit,
            "model_id": inputs.model.id,
            "model_version": inputs.model.version,
            "seed": inputs.seed,
            "config": inputs.config,
            **inputs.parameter_fields,
        },
    )
    return uuid.UUID(job_id)


def read_preview(db: Session, preview_id: uuid.UUID, owner_id: int) -> RowMapping | None:
    """The owner's preview without its results, or ``None``; starts its time again (caller commits).

    Columns: those of the job, ``inputs`` (the payload without the results) and ``ready``.
    """
    params = _owned(preview_id, owner_id)
    # While it runs, the lease is the worker's: a reader must not hide that the worker died.
    db.execute(
        text(
            f"UPDATE jobs SET heartbeat_at = now() WHERE {_OWNED} AND status <> 'running' "
            f"AND {_LEASED}"
        ),
        params,
    )
    return (
        db.execute(
            text(
                "SELECT id, status, progress, error, created_at, started_at, finished_at, "
                "payload - 'results' AS inputs, "
                "status = 'succeeded' AND payload ? 'results' AS ready "
                f"FROM jobs WHERE {_OWNED} AND (status = 'running' OR {_LEASED})"
            ),
            params,
        )
        .mappings()
        .one_or_none()
    )


def delete_preview(db: Session, preview_id: uuid.UUID, owner_id: int) -> bool:
    """Delete the owner's preview, stopping it if it runs (caller commits); whether it existed."""
    return (
        db.scalar(
            text(f"DELETE FROM jobs WHERE {_OWNED} RETURNING id"), _owned(preview_id, owner_id)
        )
        is not None
    )


def preview_results(
    db: Session,
    preview_id: uuid.UUID,
    data_version_id: int,
    group: str | None = None,
    service: str | None = None,
    indicator: str | None = None,
) -> list[dict[str, Any]]:
    """The summary values of a preview, in the columns and order of the results of a run."""
    return [
        dict(row)
        for row in db.execute(
            text(
                """
                SELECT r.unit_id, coalesce(f.properties->>'name', r.unit_id) AS unit_name,
                       r.group_id, r.service_id, r.time_label, r.indicator, r.mean, r.median,
                       r.low, r.high, r.baseline, r.baseline AS baseline_low,
                       r.baseline AS baseline_high, r.edge_effect_warning
                FROM jobs j
                CROSS JOIN LATERAL jsonb_to_recordset(j.payload->'results') AS r(
                    unit_id text, group_id text, service_id text, time_label text,
                    indicator text, mean float8, median float8, low float8, high float8,
                    baseline float8, edge_effect_warning boolean)
                LEFT JOIN data_features f ON f.data_version_id = :dv
                     AND f.layer = 'spatial_units' AND f.feature_id = r.unit_id
                WHERE j.id = :id
                  AND (CAST(:g AS text) IS NULL OR r.group_id = :g)
                  AND (CAST(:s AS text) IS NULL OR r.service_id = :s)
                  AND (CAST(:i AS text) IS NULL OR r.indicator = :i)
                ORDER BY r.unit_id, r.group_id, r.service_id, r.indicator
                """
            ),
            {"id": preview_id, "dv": data_version_id, "g": group, "s": service, "i": indicator},
        ).mappings()
    ]


def current_situation_run(db: Session, inputs: Mapping[str, Any]) -> Run | None:
    """The newest finished run of the current situation computed like this preview, or ``None``.

    Same data version, model and version, parameter set (by the SHA-256 of what is drawn), seed
    and configuration (number of draws, weight form, quantiles), so the difference shows only the
    changes: both sides use the same draws (Spec 01 R28). ``None`` for ``diagnostic-v0``, which
    computes both situations itself.
    """
    if inputs["model_id"] != BASELINE_MODEL_ID:
        return None

    def settings_of(config: Mapping[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in config.items() if k != "step_delay_s"}  # a pause, no result

    candidates = db.scalars(
        select(Run)
        .join(Job, Job.id == Run.job_id)
        .where(
            Run.is_baseline,
            Run.data_version_id == inputs["data_version_id"],
            Run.model_id == inputs["model_id"],
            Run.model_version == inputs["model_version"],
            Run.parameter_set_sha256.is_not_distinct_from(inputs.get("parameter_set_sha256")),
            Run.seed == inputs["seed"],
            Job.status == "succeeded",
        )
        .order_by(Run.created_at.desc())
    )
    wanted = settings_of(inputs["config"])
    return next((run for run in candidates if settings_of(run.config) == wanted), None)


def execute_preview(
    engine: Engine, settings: Settings, ctx: JobContext, payload: Mapping[str, Any]
) -> None:
    """Worker handler of job kind ``preview``: compute like a run, keep only the summary values.

    Raises:
        JobCancelledError: If the preview was deleted in the meantime.
        RuntimeError: If the platform was updated after the preview was queued.
    """
    model = get_registry().get(payload["model_id"])
    if (payload["code_version"], payload["model_version"]) != (settings.git_commit, model.version):
        raise RuntimeError(msg("preview.other_code"))
    data_version_id = int(payload["data_version_id"])
    with Session(engine) as db:
        area = load_study_area(db, data_version_id, payload.get("parameter_override_set") or 0)
        warned = warned_units(db, data_version_id)
    body = ScenarioBody.model_validate(payload["body"])
    out = model_output(
        ctx,
        model,
        area,
        body.to_core(ctx.job_id, "preview"),
        payload["config"],
        int(payload["seed"]),
        warned=warned,
        metadata={},
    )
    results = {
        "indicators": indicator_rows(out.result),
        "diagnostics": {**out.result.diagnostics, "diagnostic_model": model.diagnostic},
        "results": summary_rows(out, as_stored(out.result, model.sample_dtype)),
    }
    with engine.begin() as conn:
        stored = conn.execute(
            text(
                "UPDATE jobs SET payload = payload || CAST(:results AS jsonb) "
                "WHERE id = :id AND status = 'running'"
            ),
            {"id": uuid.UUID(ctx.job_id), "results": json.dumps(results)},
        )
    if stored.rowcount == 0:
        raise JobCancelledError


def expire_previews(engine: Engine) -> int:
    """Worker tick: delete the previews nobody has read for :data:`PREVIEW_KEEP`; how many."""
    with engine.begin() as conn:
        deleted = conn.execute(
            text(
                "DELETE FROM jobs WHERE kind = 'preview' AND status <> 'running' "
                f"AND NOT ({_LEASED})"
            ),
            {"keep": PREVIEW_KEEP},
        ).rowcount
    if deleted:
        log.info("deleted %d preview(s) that nobody reads any more", deleted)
    return deleted
