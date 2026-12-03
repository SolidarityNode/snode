"""Retention of run samples: expiry, keep, deletion, locked samples export, recompute (#41).

ADR 0017, "Retention of samples".
"""

from __future__ import annotations

import io
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from solidaritynode_backend.orm import Job, Run
from solidaritynode_backend.services.retention import RECOMPUTE_JOB_KIND, expire_samples
from solidaritynode_backend.services.samples import file_sha256
from tests.conftest import CLOSE_E02, import_version

LATER = timedelta(days=31)


def _run(as_admin: Any, as_analyst: Any, worker: Any) -> dict[str, Any]:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    run: dict[str, Any] = as_analyst.post("/runs", json={"scenario_id": sid, "seed": 1}).json()
    worker.run_until_idle()
    done: dict[str, Any] = as_analyst.get(f"/runs/{run['id']}").json()
    assert done["status"] == "succeeded"
    return done


def _path(settings: Any, run_id: str) -> Path:
    return Path(settings.results_dir) / "runs" / run_id / "samples.parquet"


def _expire(engine: Any, settings: Any) -> list[str]:
    return [str(e.run_id) for e in expire_samples(engine, settings, now=datetime.now(UTC) + LATER)]


def test_samples_expire_after_the_retention_period(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker, settings, engine
) -> None:
    run = _run(as_admin, as_analyst, worker)
    assert run["samples_state"] == "available"
    assert run["samples_keep"] is False
    expires = datetime.fromisoformat(run["samples_expires_at"])
    assert timedelta(days=29.9) < expires - datetime.now(UTC) <= timedelta(days=30)

    assert expire_samples(engine, settings) == []  # nothing expires today
    deleted = _expire(engine, settings)
    assert run["id"] in deleted
    assert not _path(settings, run["id"]).exists()

    after = as_analyst.get(f"/runs/{run['id']}").json()
    assert after["samples_state"] == "deleted"
    assert after["samples_expires_at"] is None
    assert after["samples_deleted_at"] is not None
    # Summaries stay, and the summary export still works.
    results = as_analyst.get(f"/runs/{run['id']}/results").json()
    assert results
    assert all(r["median"] is not None for r in results)
    assert as_analyst.get(f"/runs/{run['id']}/export").status_code == 200
    locked = as_analyst.get(f"/runs/{run['id']}/export", params={"samples": "true"})
    assert locked.status_code == 409
    assert "deleted after the retention period" in locked.json()["detail"]


def test_dry_run_deletes_nothing(as_admin, as_analyst, worker, settings, engine) -> None:  # type: ignore[no-untyped-def]
    run = _run(as_admin, as_analyst, worker)
    listed = expire_samples(engine, settings, now=datetime.now(UTC) + LATER, dry_run=True)
    assert [str(e.run_id) for e in listed].count(run["id"]) == 1
    assert all(e.bytes > 0 for e in listed)
    assert _path(settings, run["id"]).exists()
    assert as_analyst.get(f"/runs/{run['id']}").json()["samples_state"] == "available"


def test_kept_runs_are_never_deleted_and_only_admins_keep(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, as_viewer, worker, settings, engine
) -> None:
    run = _run(as_admin, as_analyst, worker)
    for client in (as_analyst, as_viewer):
        refused = client.put(f"/runs/{run['id']}/samples/keep", json={"keep": True})
        assert refused.status_code == 403
    kept = as_admin.put(f"/runs/{run['id']}/samples/keep", json={"keep": True}).json()
    assert kept["samples_keep"] is True
    assert kept["samples_expires_at"] is None
    assert run["id"] not in _expire(engine, settings)
    assert _path(settings, run["id"]).exists()
    as_admin.put(f"/runs/{run['id']}/samples/keep", json={"keep": False})
    assert run["id"] in _expire(engine, settings)


def test_a_viewer_recomputes_the_same_samples_into_the_same_run(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, as_viewer, worker, settings, engine
) -> None:
    run = _run(as_admin, as_analyst, worker)
    _expire(engine, settings)

    first = as_viewer.post(f"/runs/{run['id']}/samples/recompute")
    assert first.status_code == 200, first.text
    assert first.json()["samples_state"] == "recomputing"
    # A second request while one is queued joins it.
    as_analyst.post(f"/runs/{run['id']}/samples/recompute")
    with Session(engine) as db:
        jobs = db.scalar(select(func.count()).where(Job.kind == RECOMPUTE_JOB_KIND))
        assert jobs == 1
    worker.run_until_idle()

    after = as_viewer.get(f"/runs/{run['id']}").json()
    assert after["samples_state"] == "available"
    assert after["samples_deleted_at"] is None
    assert after["id"] == run["id"]
    assert file_sha256(_path(settings, run["id"])) == run["samples_sha256"]
    assert datetime.fromisoformat(after["samples_expires_at"]) > datetime.fromisoformat(
        run["samples_expires_at"]
    )
    export = as_viewer.get(f"/runs/{run['id']}/export", params={"samples": "true"})
    assert export.status_code == 200
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        assert "samples.parquet" in archive.namelist()
        data = archive.read("samples.parquet")
    assert data == _path(settings, run["id"]).read_bytes()


def test_a_recompute_that_differs_replaces_nothing(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker, settings, engine
) -> None:
    run = _run(as_admin, as_analyst, worker)
    _expire(engine, settings)
    with engine.begin() as conn:  # as if the platform had changed since the run
        conn.execute(
            text("UPDATE runs SET samples_sha256 = :h WHERE id = :r"),
            {"h": "0" * 64, "r": uuid.UUID(run["id"])},
        )
    as_analyst.post(f"/runs/{run['id']}/samples/recompute")
    worker.run_until_idle()
    with Session(engine) as db:
        stored = db.get(Run, uuid.UUID(run["id"]))
        assert stored is not None
        assert stored.samples_recompute_job_id is not None
        job = db.get(Job, stored.samples_recompute_job_id)
        assert job is not None
        assert job.status == "failed"
        assert "differ from the recorded ones" in (job.error or "")
    assert as_analyst.get(f"/runs/{run['id']}").json()["samples_state"] == "deleted"
    assert not _path(settings, run["id"]).exists()
    assert not any(_path(settings, run["id"]).parent.glob("*.parquet"))


def test_reusing_a_run_with_deleted_samples_recomputes_them(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker, settings, engine
) -> None:
    run = _run(as_admin, as_analyst, worker)
    _expire(engine, settings)
    again = as_analyst.post("/runs", json={"scenario_id": run["scenario_id"], "seed": 1}).json()
    assert again["id"] == run["id"]
    assert again["reused"] is True
    assert again["samples_state"] == "recomputing"
    worker.run_until_idle()
    assert as_analyst.get(f"/runs/{run['id']}").json()["samples_state"] == "available"


def test_recompute_of_available_samples_does_nothing(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker
) -> None:
    run = _run(as_admin, as_analyst, worker)
    response = as_analyst.post(f"/runs/{run['id']}/samples/recompute").json()
    assert response["samples_state"] == "available"
    assert worker.run_until_idle() == 0


def test_storage_lists_runs_with_expiry_and_keep(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker, settings, engine
) -> None:
    run = _run(as_admin, as_analyst, worker)
    storage = as_admin.get("/storage").json()
    assert storage["retention_days"] == 30
    row = next(r for r in storage["runs"] if r["run_id"] == run["id"])
    assert row["samples_state"] == "available"
    assert row["samples_bytes"] > 0
    assert row["samples_expires_at"] is not None
    assert row["scenario_name"] == CLOSE_E02["name"]
    _expire(engine, settings)
    row = next(r for r in as_admin.get("/storage").json()["runs"] if r["run_id"] == run["id"])
    assert row["samples_state"] == "deleted"
    assert row["samples_bytes"] is None
