"""Background worker: claims jobs from the PostgreSQL queue and runs them (ADR 0006).

Runs as its own compose service (``python -m solidaritynode_backend.worker``). One job at a time:

* claims the oldest queued job with ``SELECT … FOR UPDATE SKIP LOCKED`` in a short transaction
  that commits **before** the job runs, so no transaction or row lock is held while it runs;
* while the job runs, a separate thread renews the job's lease (``jobs.heartbeat_at``) every
  ``job_heartbeat_seconds``;
* reports progress to the job row; a cancel request, or a job over the maximum runtime of its
  kind (``job_max_runtime_seconds``), stops the job at its next progress step;
* on ``SIGTERM``/``SIGINT`` (for example ``make stop SERVICE=worker``) it marks the running job
  failed with a clear message and exits;
* at start and periodically it marks **any** running job whose heartbeat is older than
  ``job_stale_seconds`` as failed (its worker died, for example after ``SIGKILL``). The worker
  name is only recorded for logs;
* when its database connection drops while it runs (database restart, network blip, connection
  killed), it logs one warning, waits with exponential backoff (1 s doubling to 30 s) and
  reconnects, then logs one line when the connection is back and sweeps stale jobs at once, with
  no traceback, also when a job was running. That job stays ``running`` until the stale-job
  sweep fails it (no new state). A lost connection is an ``OperationalError`` without a SQLSTATE
  (raised by the client) or with a connection SQLSTATE (class 08, 57P01-57P03, 53300); a
  statement timeout, deadlock or serialization failure is not one. Errors at start (role check,
  first sweep), for example a wrong database URL or password, still end the process.
"""

from __future__ import annotations

import contextlib
import logging
import signal
import sys
import time
import uuid
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime
from functools import partial
from threading import Event, Thread
from types import FrameType
from typing import Any

from solidaritynode_core.model.messages import InputDataError
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import DBAPIError, OperationalError

from solidaritynode_backend.config import Settings, get_settings
from solidaritynode_backend.jobs import JobCancelledError, JobContext, JobStatus, JobTimedOutError
from solidaritynode_backend.messages import BACKEND_MESSAGES, msg
from solidaritynode_backend.services.installation import RoleMismatchError, check_role
from solidaritynode_backend.services.previews import (
    PREVIEW_CHECK_SECONDS,
    PREVIEW_JOB_KIND,
    execute_preview,
    expire_previews,
)
from solidaritynode_backend.services.retention import (
    RECOMPUTE_JOB_KIND,
    execute_recompute,
    expire_periodic,
)
from solidaritynode_backend.services.runs import RUN_JOB_KIND, execute_run

__all__ = ["Handler", "Worker", "WorkerStoppedError", "main"]

log = logging.getLogger("solidaritynode.worker")

type Handler = Callable[[JobContext, Mapping[str, Any]], None]

INTERRUPTED = BACKEND_MESSAGES["run.interrupted"]
TIMED_OUT = BACKEND_MESSAGES["run.timed_out"]

# Backoff while the database cannot be reached (issue #18): first wait, then doubled up to the cap.
RECONNECT_FIRST_S = 1.0
RECONNECT_MAX_S = 30.0


# SQLSTATEs (PostgreSQL, appendix A) that mean the server dropped or refuses the connection, besides
# class 08 (connection exception): admin or crash shutdown, cannot connect now, too many
# connections. Errors on a working connection, such as a statement timeout (57014), a deadlock
# (40P01) or a serialization failure (40001), are not a lost connection and are not retried.
_LOST_SQLSTATES = frozenset({"57P01", "57P02", "57P03", "53300"})


def _connection_lost(exc: BaseException) -> bool:
    """Whether an error means the database connection is gone (retry), not a failed statement.

    True when SQLAlchemy invalidated the connection, or for an ``OperationalError`` raised by the
    client without a SQLSTATE (connection refused, host not found, connection closed) or with one
    of the connection SQLSTATEs above.
    """
    if not isinstance(exc, DBAPIError):
        return False
    if exc.connection_invalidated:
        return True
    if not isinstance(exc, OperationalError):
        return False
    sqlstate = getattr(exc.orig, "sqlstate", None)
    if sqlstate is None:
        return True
    return str(sqlstate).startswith("08") or sqlstate in _LOST_SQLSTATES


def _interrupted(kind: str, worker: str, when: str) -> str:
    """Why a job of ``kind`` stopped with its worker; a preview has its own text."""
    template = BACKEND_MESSAGES.get(f"{kind}.interrupted", INTERRUPTED)
    return template.format(worker=worker, when=when)


def _utc(moment: datetime | None = None) -> str:
    return (moment or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


class WorkerStoppedError(BaseException):
    """Raised in the main thread when the worker is asked to stop during a job."""


class _DbJobContext:
    def __init__(
        self, engine: Engine, job_id: uuid.UUID, kind: str, max_runtime_s: float | None
    ) -> None:
        self._engine = engine
        self._id = job_id
        self._kind = kind
        self._limit = max_runtime_s
        self._deadline = None if max_runtime_s is None else time.monotonic() + max_runtime_s

    @property
    def job_id(self) -> str:
        return str(self._id)

    def progress(self, fraction: float) -> None:
        if self._deadline is not None and time.monotonic() > self._deadline:
            assert self._limit is not None
            raise JobTimedOutError(self._kind, self._limit)
        percent = max(0.0, min(100.0, 100.0 * fraction))
        with self._engine.begin() as conn:
            cancel = conn.execute(
                text("UPDATE jobs SET progress = :p WHERE id = :id RETURNING cancel_requested"),
                {"p": percent, "id": self._id},
            ).scalar_one_or_none()
        if cancel is None or cancel:  # no row: a preview deleted while it ran (ADR 0017)
            raise JobCancelledError


class _Heartbeat:
    """Renew a running job's lease (``jobs.heartbeat_at``) from a separate thread."""

    def __init__(self, engine: Engine, job_id: uuid.UUID, interval_s: float) -> None:
        self._engine = engine
        self._id = job_id
        self._interval = interval_s
        self._stop = Event()
        self._thread = Thread(target=self._loop, name=f"heartbeat-{job_id}", daemon=True)

    def _loop(self) -> None:
        while not self._stop.wait(self._interval):
            try:
                with self._engine.begin() as conn:
                    conn.execute(
                        text(
                            "UPDATE jobs SET heartbeat_at = now() "
                            "WHERE id = :id AND status = 'running'"
                        ),
                        {"id": self._id},
                    )
            except (
                Exception
            ) as exc:  # a database hiccup must not kill the job; the next beat retries
                # A lost connection is logged without a traceback (#18); other errors with one.
                log.warning(
                    "job %s: heartbeat failed (%s)",
                    self._id,
                    type(exc).__name__,
                    exc_info=not _connection_lost(exc),
                )

    @contextlib.contextmanager
    def running(self) -> Iterator[None]:
        self._thread.start()
        try:
            yield
        finally:
            self._stop.set()
            self._thread.join()


class Worker:
    """Consume the job queue.

    Args:
        engine: Database engine.
        name: Worker name, recorded on claimed jobs and in logs only.
        handlers: Handler per job kind.
        heartbeat_s: Seconds between lease renewals of the running job.
        stale_s: A running job whose heartbeat is older than this is failed by any worker.
        max_runtime_s: Optional maximum runtime in seconds per job kind.
        periodic: ``(interval in seconds, function)`` pairs the worker calls while idle, at most
            once per interval each (for example queuing the hub sync, ADR 0006 and 0014). This
            is a tick, not a general scheduler.
    """

    def __init__(
        self,
        engine: Engine,
        name: str,
        handlers: Mapping[str, Handler],
        *,
        heartbeat_s: float = 10.0,
        stale_s: float = 120.0,
        max_runtime_s: Mapping[str, float] | None = None,
        periodic: list[tuple[float, Callable[[], object]]] | None = None,
    ) -> None:
        """Configure the worker."""
        self.periodic = list(periodic or [])
        self.engine = engine
        self.name = name
        self.handlers = dict(handlers)
        self.heartbeat_s = heartbeat_s
        self.stale_s = stale_s
        self.max_runtime_s = dict(max_runtime_s or {})

    def _finish(self, job_id: uuid.UUID, status: JobStatus, error: str | None) -> None:
        # Only a job that is still running is finished: if a sweep already failed it as stale,
        # that verdict stands (its results were not trusted).
        with self.engine.begin() as conn:
            result = conn.execute(
                text(
                    "UPDATE jobs SET status = :s, error = :e, finished_at = now(), "
                    "progress = CASE WHEN :s = 'succeeded' THEN 100 ELSE progress END "
                    "WHERE id = :id AND status = 'running'"
                ),
                {"s": status.value, "e": error, "id": job_id},
            )
        if result.rowcount == 0:
            log.warning("job %s was no longer running; %s not recorded", job_id, status.value)

    def fail_stale(self) -> int:
        """Mark running jobs whose heartbeat is older than ``stale_s`` as failed; return how many.

        Any worker may do this, whichever worker ran the job: its lease expired, so that worker is
        gone (killed, crashed, or cut off from the database).
        """
        with self.engine.begin() as conn:
            rows = conn.execute(
                text(
                    "SELECT id, kind, worker, coalesce(heartbeat_at, started_at) AS beat FROM jobs "
                    "WHERE status = 'running' AND coalesce(heartbeat_at, started_at) "
                    "< now() - make_interval(secs => :stale) FOR UPDATE SKIP LOCKED"
                ),
                {"stale": self.stale_s},
            ).all()
            for row in rows:
                when = (
                    msg("run.no_heartbeat", time=_utc(row.beat))
                    if row.beat
                    else msg("run.never_started")
                )
                conn.execute(
                    text(
                        "UPDATE jobs SET status = 'failed', error = :e, finished_at = now() "
                        "WHERE id = :id"
                    ),
                    {
                        "e": _interrupted(row.kind, row.worker or "unknown", when),
                        "id": row.id,
                    },
                )
                log.warning("job %s of worker %s failed as stale (%s)", row.id, row.worker, when)
        return len(rows)

    def claim(self) -> tuple[uuid.UUID, str, dict[str, Any]] | None:
        """Claim the oldest queued job, or return ``None``."""
        with self.engine.begin() as conn:
            row = conn.execute(
                text(
                    "SELECT id, kind, payload FROM jobs WHERE status = 'queued' "
                    "ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED"
                )
            ).one_or_none()
            if row is None:
                return None
            conn.execute(
                text(
                    "UPDATE jobs SET status = 'running', worker = :w, started_at = now(), "
                    "heartbeat_at = now(), progress = 0 WHERE id = :id"
                ),
                {"w": self.name, "id": row.id},
            )
        # The claim transaction has committed here: the job runs with no transaction or row lock
        # held (ADR 0006), so the API can read and flag it and a sweep can fail it.
        return row.id, row.kind, dict(row.payload)

    def run_once(self) -> bool:
        """Run one queued job if there is one; return whether a job was run."""
        claimed = self.claim()
        if claimed is None:
            return False
        self.execute(*claimed)
        return True

    def execute(self, job_id: uuid.UUID, kind: str, payload: Mapping[str, Any]) -> None:
        """Run one claimed job with its handler and record the final state."""
        handler = self.handlers.get(kind)
        if handler is None:
            self._finish(job_id, JobStatus.FAILED, f"no handler for job kind {kind!r}")
            return
        log.info("job %s (%s) started by %s", job_id, kind, self.name)
        ctx = _DbJobContext(self.engine, job_id, kind, self.max_runtime_s.get(kind))
        try:
            with _Heartbeat(self.engine, job_id, self.heartbeat_s).running():
                handler(ctx, payload)
        except JobTimedOutError as exc:
            message = TIMED_OUT.format(limit=exc.limit_s, kind=exc.kind)
            self._finish(job_id, JobStatus.FAILED, message)
            log.warning("job %s stopped: over the maximum runtime of %g s", job_id, exc.limit_s)
        except JobCancelledError:
            self._finish(job_id, JobStatus.CANCELLED, msg("run.cancelled_running"))
            log.info("job %s cancelled", job_id)
        except WorkerStoppedError:
            self._finish(job_id, JobStatus.FAILED, _interrupted(kind, self.name, _utc()))
            log.warning("job %s interrupted by worker stop", job_id)
            raise
        except InputDataError as exc:  # already a text for people: no exception name before it
            self._finish(job_id, JobStatus.FAILED, str(exc))
            log.warning("job %s failed: %s", job_id, exc)
        except Exception as exc:
            if _connection_lost(exc):
                # Nothing can be recorded without the database: the job stays running and the
                # stale-job sweep fails it; ``serve`` logs the lost connection once and retries.
                raise
            log.exception("job %s failed", job_id)
            self._finish(
                job_id,
                JobStatus.FAILED,
                msg("run.failed_exception", type=type(exc).__name__, detail=exc),
            )
        else:
            self._finish(job_id, JobStatus.SUCCEEDED, None)
            log.info("job %s succeeded", job_id)

    def run_until_idle(self) -> int:
        """Run queued jobs until the queue is empty; return how many ran (tests, CLI)."""
        count = 0
        while self.run_once():
            count += 1
        return count

    def serve(self, stop: Event, poll_s: float) -> None:
        """Poll the queue until ``stop`` is set, failing stale jobs every ``heartbeat_s``.

        A lost database connection does not end the loop: it is logged once, retried with
        exponential backoff (``RECONNECT_FIRST_S`` doubling to ``RECONNECT_MAX_S``; ``stop``
        interrupts the wait), and logged once more when it is back, followed by a stale sweep.
        """
        last_sweep = float("-inf")
        last_tick = [float("-inf")] * len(self.periodic)
        backoff: float | None = None  # None while connected
        while not stop.is_set():
            try:
                if time.monotonic() - last_sweep >= self.heartbeat_s:
                    self.fail_stale()
                    last_sweep = time.monotonic()
                    if backoff is not None:  # every retry starts with this sweep
                        backoff = None
                        log.info("database connection restored")
                for i, (interval, function) in enumerate(self.periodic):
                    if time.monotonic() - last_tick[i] >= interval:
                        last_tick[i] = time.monotonic()
                        try:
                            function()
                        except Exception:  # a failed tick must not stop the worker
                            log.warning("periodic task failed", exc_info=True)
                ran = self.run_once()
            except DBAPIError as exc:
                if not _connection_lost(exc):
                    raise
                if backoff is None:
                    backoff = RECONNECT_FIRST_S
                    log.warning(
                        "database connection lost (%s); retrying with backoff",
                        type(exc.orig).__name__ if exc.orig is not None else type(exc).__name__,
                    )
                else:
                    backoff = min(2 * backoff, RECONNECT_MAX_S)
                last_sweep = float("-inf")  # sweep again as soon as the connection is back
                stop.wait(backoff)
                continue
            if not ran:
                stop.wait(poll_s)


def build_worker(settings: Settings, engine: Engine | None = None) -> Worker:
    """Return a worker with the platform's handlers, plus the hub's when ``DEPLOYMENT_MODE=hub``."""
    engine = engine or create_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)
    handlers: dict[str, Handler] = {
        RUN_JOB_KIND: partial(execute_run, engine, settings),
        RECOMPUTE_JOB_KIND: partial(execute_recompute, engine, settings),
        PREVIEW_JOB_KIND: partial(execute_preview, engine, settings),
    }
    if settings.deployment_mode == "hub":
        from solidaritynode_backend.services.hub.base import BASE_JOB_KIND, run_base
        from solidaritynode_backend.services.hub.edges import CHECK_JOB_KIND, run_network_check
        from solidaritynode_backend.services.hub.publish import PUBLISH_JOB_KIND, run_publish

        handlers[BASE_JOB_KIND] = partial(run_base, engine, settings)
        handlers[CHECK_JOB_KIND] = partial(run_network_check, engine, settings)
        handlers[PUBLISH_JOB_KIND] = partial(run_publish, engine, settings)
    # Retention of run samples (ADR 0017): delete expired samples files, at most once per check;
    # and the previews nobody reads any more.
    periodic: list[tuple[float, Callable[[], object]]] = [
        (settings.samples_retention_check_seconds, partial(expire_periodic, engine, settings)),
        (PREVIEW_CHECK_SECONDS, partial(expire_previews, engine)),
    ]
    if settings.deployment_mode == "municipality":
        from solidaritynode_backend.services.submissions import (
            DOWNLOAD_JOB_KIND,
            SYNC_JOB_KIND,
            queue_sync_periodic,
            run_download,
            run_sync,
        )

        handlers[SYNC_JOB_KIND] = partial(run_sync, engine, settings)
        handlers[DOWNLOAD_JOB_KIND] = partial(run_download, engine, settings)
        if settings.hub_link_enabled:
            periodic.append((settings.hub_sync_seconds, partial(queue_sync_periodic, engine)))
    return Worker(
        engine,
        settings.worker_name,
        handlers,
        heartbeat_s=settings.job_heartbeat_seconds,
        stale_s=settings.job_stale_seconds,
        max_runtime_s=settings.max_runtimes(),
        periodic=periodic,
    )


def main() -> int:
    """Entry point of the worker service."""
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    worker = build_worker(settings)
    try:
        check_role(worker.engine, settings.deployment_mode)
    except RoleMismatchError as exc:
        log.error("%s", exc)
        return 2
    stop = Event()

    def on_signal(signum: int, _frame: FrameType | None) -> None:
        log.info("signal %s: stopping", signum)
        stop.set()
        raise WorkerStoppedError

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    recovered = worker.fail_stale()
    if recovered:
        log.warning("marked %d interrupted job(s) as failed", recovered)
    log.info("worker %s ready (queue: PostgreSQL)", settings.worker_name)
    with contextlib.suppress(WorkerStoppedError):
        worker.serve(stop, settings.worker_poll_s)
    log.info("worker %s stopped", settings.worker_name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
