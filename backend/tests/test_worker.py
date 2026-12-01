"""Worker lease (heartbeat), stale-job sweep, maximum runtime, claim transaction (ADR 0006) and
reconnecting after a dropped database connection (#18)."""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from typing import Any, cast

import pytest
from psycopg import errors
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from solidaritynode_backend import worker as worker_module
from solidaritynode_backend.config import Settings
from solidaritynode_backend.jobs import JobContext, PostgresJobRunner
from solidaritynode_backend.worker import Handler, Worker
from tests.conftest import DEFAULT_SERVER


def _submit(engine: Engine, kind: str = "test") -> uuid.UUID:
    with Session(engine) as db, db.begin():
        return uuid.UUID(PostgresJobRunner(db).submit(kind, {}))


def _job(engine: Engine, job_id: uuid.UUID) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT status, error, worker, heartbeat_at, started_at FROM jobs WHERE id = :id"),
            {"id": job_id},
        ).one()


def _worker(engine: Engine, name: str, handlers: Mapping[str, Handler], **kw: Any) -> Worker:
    return Worker(engine, name, handlers, **kw)


def _noop(ctx: JobContext, payload: Mapping[str, Any]) -> None:
    ctx.progress(1.0)


def test_stale_heartbeat_is_failed_by_a_different_worker(engine: Engine) -> None:
    dead = _worker(engine, "worker-a", {"test": _noop})
    other = _worker(engine, "worker-b", {"test": _noop}, stale_s=120)
    stale, fresh = _submit(engine), _submit(engine)
    assert dead.claim() is not None
    assert dead.claim() is not None
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE jobs SET heartbeat_at = now() - interval '5 minutes' WHERE id = :id"),
            {"id": stale},
        )
    assert other.fail_stale() == 1
    row = _job(engine, stale)
    assert row.status == "failed"
    assert row.error.startswith("Interrupted: the worker (worker-a) stopped")
    assert "no heartbeat since" in row.error
    assert row.error.endswith("Start the run again.")
    assert _job(engine, fresh).status == "running"  # lease still valid: left alone
    assert other.fail_stale() == 0


def test_heartbeat_is_renewed_from_a_separate_thread_while_a_job_runs(engine: Engine) -> None:
    seen: list[Any] = []

    def slow(ctx: JobContext, payload: Mapping[str, Any]) -> None:
        time.sleep(0.4)  # no progress call: only the heartbeat thread touches the row
        seen.append(_job(engine, uuid.UUID(ctx.job_id)))

    job_id = _submit(engine)
    assert _worker(engine, "w", {"test": slow}, heartbeat_s=0.05, stale_s=1).run_once()
    assert seen[0].status == "running"
    assert seen[0].heartbeat_at > seen[0].started_at
    assert _job(engine, job_id).status == "succeeded"


def test_a_job_failed_as_stale_is_not_resurrected_by_its_worker(engine: Engine) -> None:
    def swept(ctx: JobContext, payload: Mapping[str, Any]) -> None:
        with engine.begin() as conn:  # another worker fails the job meanwhile
            conn.execute(text("UPDATE jobs SET status = 'failed', error = 'Interrupted: x'"))

    job_id = _submit(engine)
    _worker(engine, "w", {"test": swept}).run_once()
    assert _job(engine, job_id).status == "failed"


def test_max_runtime_cancels_and_fails_the_job(engine: Engine) -> None:
    progressed: list[float] = []

    def long(ctx: JobContext, payload: Mapping[str, Any]) -> None:
        for step in range(1, 50):
            time.sleep(0.02)
            ctx.progress(step / 50)
            progressed.append(step / 50)

    job_id = _submit(engine, "long")
    worker = _worker(engine, "w", {"long": long}, max_runtime_s={"long": 0.1})
    assert worker.run_once()
    row = _job(engine, job_id)
    assert row.status == "failed"
    assert row.error.startswith("Stopped: the job ran longer than the maximum runtime of 0.1 s")
    assert "'long' jobs" in row.error
    assert "SOLIDARITYNODE_JOB_MAX_RUNTIME_SECONDS" in row.error
    assert 0 < len(progressed) < 49  # stopped at a progress step, well before the end
    other = _submit(engine, "other")  # kinds without a limit are not affected
    unlimited = _worker(engine, "w", {"other": long}, max_runtime_s={"long": 0.1})
    assert unlimited.run_once()
    assert _job(engine, other).status == "succeeded"


def test_claim_commits_before_the_job_runs(engine: Engine) -> None:
    checks: dict[str, Any] = {}

    def probe(ctx: JobContext, payload: Mapping[str, Any]) -> None:
        with engine.begin() as conn:
            # Another session sees the claim (committed) and can lock the row at once: the worker
            # holds no row lock. NOWAIT raises instead of waiting if a lock were held.
            checks["status"] = conn.execute(
                text("SELECT status FROM jobs WHERE id = :id FOR UPDATE NOWAIT"),
                {"id": uuid.UUID(ctx.job_id)},
            ).scalar_one()
            checks["idle_in_transaction"] = conn.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                    "AND pid <> pg_backend_pid() AND state LIKE 'idle in transaction%'"
                )
            ).scalar_one()

    _submit(engine)
    assert _worker(engine, "w", {"test": probe}).run_once()
    assert checks == {"status": "running", "idle_in_transaction": 0}


def test_job_timing_settings() -> None:
    assert Settings().max_runtimes() == {}  # default: no limit, also for the diagnostic model
    limits = Settings(job_max_runtime_seconds="run=3600, other=1.5").max_runtimes()
    assert limits == {"run": 3600.0, "other": 1.5}
    with pytest.raises(ValueError, match="kind=seconds"):
        Settings(job_max_runtime_seconds="run")
    with pytest.raises(ValueError, match="twice"):
        Settings(job_heartbeat_seconds=100, job_stale_seconds=120)


# --- Reconnecting after a dropped database connection (#18) ---------------------------------

WORKER_APP = "sn-test-worker-18"


def _wait_for(condition: Callable[[], bool], timeout_s: float = 10.0) -> None:
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.02)


def _connection_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        r
        for r in caplog.records
        if r.name == "solidaritynode.worker" and "database connection" in r.getMessage()
    ]


def _serve(worker: Worker, stop: threading.Event, poll_s: float) -> threading.Thread:
    thread = threading.Thread(target=worker.serve, args=(stop, poll_s), daemon=True)
    thread.start()
    return thread


class _FlakyEngine:
    """An engine whose first ``failures`` transactions fail as if the connection dropped."""

    def __init__(self, engine: Engine, failures: int) -> None:
        self._engine = engine
        self.failures = failures
        self.calls = 0

    def begin(self) -> Any:
        self.calls += 1
        if self.calls <= self.failures:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))
        return self._engine.begin()


class _RecordingStop(threading.Event):
    """A stop event that records each wait instead of sleeping, and stops at the poll wait."""

    def __init__(self, poll_s: float) -> None:
        super().__init__()
        self.poll_s = poll_s
        self.waits: list[float] = []

    def wait(self, timeout: float | None = None) -> bool:
        assert timeout is not None
        self.waits.append(timeout)
        if timeout == self.poll_s:  # connected and idle again: end the loop
            self.set()
        return self.is_set()


def test_worker_reconnects_after_its_connections_are_killed(
    database_url: str,
    engine: Engine,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker_module, "RECONNECT_FIRST_S", 0.05)
    monkeypatch.setattr(worker_module, "RECONNECT_MAX_S", 0.2)
    caplog.set_level(logging.INFO, logger="solidaritynode.worker")
    worker_engine = create_engine(
        database_url, pool_pre_ping=True, connect_args={"application_name": WORKER_APP}
    )
    stop = threading.Event()
    worker = _worker(worker_engine, "w", {"test": _noop}, heartbeat_s=0.05, stale_s=1)
    # A database cannot refuse connections to itself: change it from the server's database.
    server = create_engine(
        os.environ.get("SOLIDARITYNODE_TEST_DATABASE_URL", DEFAULT_SERVER),
        isolation_level="AUTOCOMMIT",
    )
    name = make_url(database_url).database
    thread = _serve(worker, stop, poll_s=0.02)
    try:
        first = _submit(engine)
        _wait_for(lambda: _job(engine, first).status == "succeeded")
        with server.connect() as admin:
            # Refuse new connections, then kill the worker's: it cannot reconnect until allowed.
            admin.execute(text(f'ALTER DATABASE "{name}" ALLOW_CONNECTIONS false'))
            try:
                killed = admin.execute(
                    text(
                        "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity "
                        "WHERE application_name = :app"
                    ),
                    {"app": WORKER_APP},
                ).scalar_one()
                assert killed >= 1
                _wait_for(lambda: len(_connection_records(caplog)) >= 1)
                time.sleep(0.5)  # several failed retries while the database refuses
                assert thread.is_alive()
            finally:
                admin.execute(text(f'ALTER DATABASE "{name}" ALLOW_CONNECTIONS true'))
        second = _submit(engine)
        _wait_for(lambda: _job(engine, second).status == "succeeded")
        assert thread.is_alive()
    finally:
        stop.set()
        thread.join(timeout=5)
        worker_engine.dispose()
        server.dispose()
    assert not thread.is_alive()
    records = _connection_records(caplog)
    assert [(r.levelno, r.getMessage().split(" (")[0].split(";")[0]) for r in records] == [
        (logging.WARNING, "database connection lost"),
        (logging.INFO, "database connection restored"),
    ]
    assert all(r.exc_info is None for r in caplog.records if r.name == "solidaritynode.worker")


def test_reconnect_backoff_doubles_up_to_the_cap_and_logs_once_each(
    engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="solidaritynode.worker")
    flaky = _FlakyEngine(engine, failures=7)
    worker = _worker(cast(Engine, flaky), "w", {"test": _noop})
    stop = _RecordingStop(poll_s=0.001)
    worker.serve(stop, stop.poll_s)
    assert stop.waits == [1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0, 0.001]
    records = _connection_records(caplog)
    assert [r.levelno for r in records] == [logging.WARNING, logging.INFO]
    assert records[0].getMessage() == (
        "database connection lost (Exception); retrying with backoff"
    )
    assert records[1].getMessage() == "database connection restored"
    assert all(r.exc_info is None for r in records)


def test_stop_during_the_backoff_ends_the_worker_at_once(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_module, "RECONNECT_FIRST_S", 60.0)
    flaky = _FlakyEngine(engine, failures=1_000_000)
    stop = threading.Event()
    thread = _serve(_worker(cast(Engine, flaky), "w", {}), stop, poll_s=0.01)
    _wait_for(lambda: flaky.calls >= 1)
    time.sleep(0.05)  # now inside the 60 s backoff wait
    assert thread.is_alive()
    started = time.monotonic()
    stop.set()
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert time.monotonic() - started < 1.0


def test_a_statement_error_is_not_retried(engine: Engine) -> None:
    class Broken:
        def begin(self) -> Any:
            raise ProgrammingError("SELECT x", {}, Exception("bad statement"))

    with pytest.raises(ProgrammingError):
        _worker(cast(Engine, Broken()), "w", {}).serve(threading.Event(), 0.01)


def test_a_job_that_loses_the_connection_is_left_running_without_a_traceback(
    engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="solidaritynode.worker")

    def cut_off(ctx: JobContext, payload: Mapping[str, Any]) -> None:
        raise OperationalError("UPDATE jobs", {}, Exception("server closed the connection"))

    job_id = _submit(engine)
    stop = _RecordingStop(poll_s=0.001)
    _worker(engine, "w", {"test": cut_off}).serve(stop, stop.poll_s)
    assert stop.waits == [1.0, 0.001]  # one backoff wait, then connected and idle
    assert _job(engine, job_id).status == "running"  # left to the stale-job sweep
    records = [r for r in caplog.records if r.name == "solidaritynode.worker"]
    assert not [r for r in records if r.levelno >= logging.ERROR]
    assert all(r.exc_info is None for r in records)
    assert [r.getMessage().split(" (")[0] for r in _connection_records(caplog)] == [
        "database connection lost",
        "database connection restored",
    ]


def _psycopg_error(cls: type[Exception], sqlstate: str | None) -> Exception:
    error = cls("error")
    if sqlstate is not None:
        assert getattr(error, "sqlstate", None) == sqlstate
    return error


@pytest.mark.parametrize(
    ("error", "lost"),
    [
        (OperationalError("SELECT 1", {}, Exception("connection refused")), True),
        (OperationalError("SELECT 1", {}, _psycopg_error(errors.AdminShutdown, "57P01")), True),
        (
            OperationalError("SELECT 1", {}, _psycopg_error(errors.TooManyConnections, "53300")),
            True,
        ),
        (OperationalError("SELECT 1", {}, _psycopg_error(errors.ConnectionFailure, "08006")), True),
        (OperationalError("SELECT 1", {}, _psycopg_error(errors.QueryCanceled, "57014")), False),
        (OperationalError("SELECT 1", {}, _psycopg_error(errors.DeadlockDetected, "40P01")), False),
        (
            OperationalError("SELECT 1", {}, _psycopg_error(errors.SerializationFailure, "40001")),
            False,
        ),
        (ProgrammingError("SELECT x", {}, Exception("bad statement")), False),
        (
            ProgrammingError("SELECT 1", {}, Exception("closed"), connection_invalidated=True),
            True,
        ),
        (RuntimeError("not a database error"), False),
    ],
)
def test_which_errors_count_as_a_lost_connection(error: Exception, lost: bool) -> None:
    assert worker_module._connection_lost(error) is lost


def test_a_heartbeat_that_loses_the_connection_logs_no_traceback(
    engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="solidaritynode.worker")
    flaky = _FlakyEngine(engine, failures=1_000_000)
    beat = worker_module._Heartbeat(cast(Engine, flaky), uuid.uuid4(), 0.01)
    with beat.running():
        _wait_for(lambda: flaky.calls >= 2)
    records = [r for r in caplog.records if "heartbeat failed" in r.getMessage()]
    assert records
    assert not any(r.exc_info for r in records)
    assert records[0].getMessage().endswith("heartbeat failed (OperationalError)")
