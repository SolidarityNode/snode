"""Retention of run samples: expiry, keep, deletion and recompute (ADR 0017, #41).

A run keeps its samples file ``samples_retention_days`` (default 30) after it was written. The
worker's retention check deletes the files of expired runs unless an administrator set
**keep**; summaries, runs and versions are never deleted. **Recompute samples** is a background
job, not a new run: it executes the run's model again with its recorded scenario version, data,
configuration and seed, and puts the file back into the **same run** only if its SHA-256 equals
the recorded one; then the retention period starts again. Any role that can see the run may ask
for it; a request while one is queued or running joins it.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from solidaritynode_backend.config import Settings
from solidaritynode_backend.jobs import JobContext, JobStatus, PostgresJobRunner
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import Job, Run
from solidaritynode_backend.services.runs import run_model, samples_file
from solidaritynode_backend.services.samples import inputs_path, write_inputs, write_samples

__all__ = [
    "RECOMPUTE_JOB_KIND",
    "Expired",
    "SamplesState",
    "execute_recompute",
    "expire_periodic",
    "expire_samples",
    "expires_at",
    "request_recompute",
    "samples_state",
]

RECOMPUTE_JOB_KIND = "recompute_samples"
SamplesState = Literal["none", "available", "deleted", "recomputing"]

log = logging.getLogger("solidaritynode.retention")


def expires_at(run: Run, settings: Settings) -> datetime | None:
    """Return when the run's samples expire (``None``: no samples, kept, or already deleted)."""
    if run.samples_keep or run.samples_deleted_at is not None or run.samples_written_at is None:
        return None
    return run.samples_written_at + timedelta(days=settings.samples_retention_days)


def _recompute_running(db: Session, run: Run) -> bool:
    if run.samples_recompute_job_id is None:
        return False
    job = db.get(Job, run.samples_recompute_job_id)
    return job is not None and not JobStatus(job.status).finished


def samples_state(db: Session, run: Run) -> SamplesState:
    """Return whether the run's samples can be used now.

    ``none``: the run has no samples (not finished, or a model without draws); ``available``;
    ``deleted`` by the retention check; ``recomputing``: a recompute is queued or running.
    """
    if _recompute_running(db, run):
        return "recomputing"
    if run.samples_deleted_at is not None:
        return "deleted"
    if run.samples_path is None:
        return "none"
    return "available"


def request_recompute(db: Session, run: Run, requested_by: int | None) -> uuid.UUID | None:
    """Queue a recompute of a run's deleted samples, or join the one already queued.

    Returns the recompute job id, or ``None`` when there is nothing to recompute (the samples
    exist, or the run never had any). The caller commits.
    """
    if _recompute_running(db, run):
        return run.samples_recompute_job_id
    if run.samples_deleted_at is None or run.samples_sha256 is None:
        return None
    job_id = uuid.UUID(
        PostgresJobRunner(db).submit(
            RECOMPUTE_JOB_KIND, {"run_id": str(run.id), "requested_by": requested_by}
        )
    )
    run.samples_recompute_job_id = job_id
    db.flush()
    return job_id


def execute_recompute(
    engine: Engine, settings: Settings, ctx: JobContext, payload: Mapping[str, Any]
) -> None:
    """Worker handler of job kind ``recompute_samples`` (see the module docstring).

    Raises:
        RuntimeError: If the recomputed file differs from the run's recorded SHA-256 (nothing is
            replaced; a new run is needed) or the model version changed.
    """
    run_id = uuid.UUID(str(payload["run_id"]))
    with Session(engine) as db:
        run = db.get(Run, run_id)
        if run is None or run.samples_sha256 is None:
            raise RuntimeError(f"run {run_id} has no samples to recompute")
        if run.samples_deleted_at is None:
            return  # restored by an earlier job
        expected = run.samples_sha256
        expected_inputs = run.inputs_sha256
    out = run_model(engine, settings, ctx, run_id, require_same_code=False)
    target = samples_file(settings, run_id)
    scratch = target.with_name("samples.recompute.parquet")
    inputs_scratch = target.with_name("inputs.recompute.parquet")
    try:
        digest = write_samples(out.result, scratch, out.metadata, out.model.sample_dtype)
        if digest != expected:
            raise RuntimeError(msg("error.samples_recompute_mismatch", run=run_id))
        if expected_inputs is not None:  # input draws stored with the run (#75)
            if write_inputs(out.result, inputs_scratch, out.metadata) != expected_inputs:
                raise RuntimeError(msg("error.samples_recompute_mismatch", run=run_id))
            inputs_scratch.replace(inputs_path(target))
        scratch.replace(target)
    finally:
        scratch.unlink(missing_ok=True)
        inputs_scratch.unlink(missing_ok=True)
    with Session(engine) as db, db.begin():
        stored = db.get(Run, run_id)
        assert stored is not None
        stored.samples_path = str(target)
        stored.samples_deleted_at = None
        stored.samples_written_at = datetime.now(UTC)
    log.info("run %s: samples recomputed and verified", run_id)


@dataclass(frozen=True, slots=True)
class Expired:
    """A run whose samples were (or, in a dry run, would be) deleted."""

    run_id: uuid.UUID
    bytes: int


def expire_samples(
    engine: Engine, settings: Settings, *, now: datetime | None = None, dry_run: bool = False
) -> list[Expired]:
    """Delete the samples files of expired runs that are not kept (ADR 0017).

    Args:
        engine: Database engine.
        settings: Platform settings (``samples_retention_days``).
        now: The moment to compare with (default: the current time); tests and the CLI use it.
        dry_run: Report what would be deleted and delete nothing.

    Returns:
        The runs concerned, with the size of each file.
    """
    moment = now or datetime.now(UTC)
    cutoff = moment - timedelta(days=settings.samples_retention_days)
    done: list[Expired] = []
    with Session(engine) as db:
        candidates = db.scalars(
            select(Run)
            .where(
                Run.samples_path.is_not(None),
                Run.samples_deleted_at.is_(None),
                Run.samples_keep.is_(False),
                Run.samples_written_at.is_not(None),
                Run.samples_written_at < cutoff,
            )
            .order_by(Run.samples_written_at)
        ).all()
        for run in candidates:
            if _recompute_running(db, run):
                continue
            path = Path(str(run.samples_path))
            size = path.stat().st_size if path.is_file() else 0
            done.append(Expired(run.id, size))
            if dry_run:
                continue
            path.unlink(missing_ok=True)
            inputs_path(path).unlink(missing_ok=True)  # the input draws go with them (#75)
            run.samples_deleted_at = moment
            db.commit()
            log.info(
                "run %s: samples deleted after %g days", run.id, settings.samples_retention_days
            )
    return done


def expire_periodic(engine: Engine, settings: Settings) -> None:
    """Worker tick: run :func:`expire_samples` (errors are logged by the worker)."""
    expire_samples(engine, settings)
