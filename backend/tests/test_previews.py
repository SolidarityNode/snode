"""Previews of scenario changes that are not saved (ADR 0006, ADR 0017; #157)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from solidaritynode_backend.config import Settings
from solidaritynode_backend.jobs import JobContext
from solidaritynode_backend.services.previews import (
    PREVIEW_JOB_KIND,
    PREVIEW_KEEP,
    expire_previews,
)
from solidaritynode_backend.worker import Worker, WorkerStoppedError, build_worker
from tests.conftest import CLOSE_E02, import_version, login

STAFF: dict[str, Any] = {
    "capacity_changes": [
        {
            "facility_id": "F1",
            "service_id": "S-HC",
            "capacity_input": "staff",
            "mode": "absolute",
            "amount": 1,
        }
    ]
}
CLOSED: dict[str, Any] = CLOSE_E02["body"]  # type: ignore[assignment]
EDITOR = str(uuid.uuid4())
#: The summary values that a preview and a run have in common.
VALUES = ("mean", "median", "low", "high", "baseline", "difference", "edge_effect_warning")


@pytest.fixture
def ready(as_admin: TestClient, worker: Worker) -> None:
    """Demo data 1.0.0 with its baseline runs done (seed 1)."""
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()


def _start(client: TestClient, body: Mapping[str, Any], **fields: Any) -> dict[str, Any]:
    response = client.post(
        "/previews", json={"editor_id": EDITOR, "body": body, "seed": 1, **fields}
    )
    assert response.status_code == 201, response.text
    return dict(response.json())


def _get(client: TestClient, preview: Mapping[str, Any]) -> dict[str, Any]:
    response = client.get(f"/previews/{preview['id']}")
    assert response.status_code == 200, response.text
    return dict(response.json())


def _results(client: TestClient, path: str, **params: str) -> dict[tuple[str, ...], Any]:
    response = client.get(f"{path}/results", params=params)
    assert response.status_code == 200, response.text
    return {
        (r["unit_id"], r["group_id"], r["service_id"], r["time_label"], r["indicator"]): r
        for r in response.json()
    }


def _preview_jobs(engine: Engine) -> list[Any]:
    with engine.connect() as conn:
        return list(
            conn.execute(text("SELECT id, status, error FROM jobs WHERE kind = 'preview'")).all()
        )


def _counts(engine: Engine) -> tuple[int, ...]:
    with engine.connect() as conn:
        return tuple(
            int(conn.execute(text(f"SELECT count(*) FROM {t}")).scalar_one())
            for t in ("runs", "scenarios", "scenario_versions", "run_results", "run_tables")
        )


def _files(settings: Settings) -> set[Path]:
    return set(settings.results_dir.rglob("*"))


def _age(engine: Engine, by: timedelta) -> None:
    """Let ``by`` pass since anyone read or renewed a preview."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE jobs SET heartbeat_at = heartbeat_at - :by, created_at = created_at - :by "
                "WHERE kind = 'preview'"
            ),
            {"by": by},
        )


@pytest.mark.parametrize(
    ("body", "seed", "config"),
    [
        (STAFF, 1, {}),
        ({**STAFF, **CLOSED}, 7, {"n_samples": 200}),
        (STAFF, 1, {"w_form": "cutoff"}),
    ],
)
def test_a_preview_gives_the_numbers_of_the_run(
    as_analyst: TestClient,
    worker: Worker,
    ready: None,
    body: dict[str, Any],
    seed: int,
    config: dict[str, Any],
) -> None:
    preview = _start(as_analyst, body, seed=seed, config=config)
    assert (preview["status"], preview["indicators"]) == ("queued", [])
    assert worker.run_until_idle() == 1
    preview = _get(as_analyst, preview)
    assert preview["status"] == "succeeded", preview["error"]

    saved = as_analyst.post(
        "/scenarios",
        json={"name": "X", "description": "", "visibility": "private", "body": body},
    ).json()
    started = as_analyst.post(
        "/runs", json={"scenario_id": saved["id"], "seed": seed, "config": config}
    )
    assert started.status_code == 201, started.text
    worker.run_until_idle()
    run = as_analyst.get(f"/runs/{started.json()['id']}").json()
    assert run["status"] == "succeeded", run["error"]

    values = _results(as_analyst, f"/previews/{preview['id']}")
    of_run = _results(as_analyst, f"/runs/{run['id']}")
    assert values
    assert values.keys() == of_run.keys()
    names = ("mean", "median", "low", "high", "edge_effect_warning", "unit_name")
    for key, row in values.items():
        assert {n: row[n] for n in names} == {n: of_run[key][n] for n in names}, key
    same = ("data_version_id", "model_id", "model_version", "seed", "interval_quantiles")
    same += ("parameter_set_version", "parameter_set_sha256", "w_form", "indicators")
    same += ("diagnostics", "all_residents")
    for name in same:
        assert preview[name] == run[name], name
    assert preview["n_samples"] == run["config"]["n_samples"]


def test_every_value_has_its_range_and_the_difference_from_the_same_draws(
    as_analyst: TestClient, worker: Worker, ready: None
) -> None:
    preview = _start(as_analyst, STAFF)
    worker.run_until_idle()
    preview = _get(as_analyst, preview)
    assert preview["n_samples"] == 1000
    assert preview["interval_quantiles"] == [0.05, 0.95]
    baseline = next(
        r
        for r in as_analyst.get("/runs", params={"baseline": True}).json()
        if r["model_id"] == preview["model_id"]
    )
    assert preview["current_situation_run_id"] == baseline["id"]
    before = _results(as_analyst, f"/runs/{baseline['id']}", service="S-HC", group="ALL")
    after = _results(as_analyst, f"/previews/{preview['id']}", service="S-HC", group="ALL")
    assert after.keys() == before.keys()
    computed = {k: r for k, r in after.items() if r["median"] is not None}
    assert computed
    for key, row in computed.items():
        assert row["low"] <= row["median"] <= row["high"]
        assert row["baseline"] == before[key]["median"]
        assert (row["baseline_low"], row["baseline_high"]) == (
            before[key]["low"],
            before[key]["high"],
        )
        assert row["difference"] == row["median"] - before[key]["median"]
    assert any(r["difference"] > 0 for k, r in computed.items() if k[4] == "supply")

    # Another seed or number of draws has no matching run: no difference instead of a noisy one.
    for other in ({"seed": 2}, {"config": {"n_samples": 200}}):
        preview = _start(as_analyst, STAFF, **other)
        worker.run_until_idle()
        assert _get(as_analyst, preview)["current_situation_run_id"] is None
        rows = _results(as_analyst, f"/previews/{preview['id']}")
        assert all(r["baseline"] is None and r["difference"] is None for r in rows.values())


def test_a_preview_saves_nothing_and_is_in_no_list(
    as_analyst: TestClient, worker: Worker, ready: None, engine: Engine, settings: Settings
) -> None:
    def seen() -> list[Any]:
        listed = [as_analyst.get(p).json() for p in ("/runs", "/scenarios")]
        baseline = next(r for r in listed[0] if r["model_id"] == "paper1-service-gap")
        compared = as_analyst.get(f"/runs/{baseline['id']}/compare").json()
        return [*listed, compared["run_b"]["id"]]

    before = (_counts(engine), _files(settings), seen())
    preview = _start(as_analyst, STAFF)
    worker.run_until_idle()
    assert _get(as_analyst, preview)["status"] == "succeeded"
    assert (_counts(engine), _files(settings), seen()) == before
    for path in ("", "/results", "/compare", "/export", "/totals"):
        assert as_analyst.get(f"/runs/{preview['id']}{path}").status_code == 404
    baseline = as_analyst.get("/runs", params={"baseline": True}).json()[0]["id"]
    compared = as_analyst.get(f"/runs/{baseline}/compare", params={"with": preview["id"]})
    assert compared.status_code == 404
    assert as_analyst.get("/previews").status_code == 405  # there is no list of previews

    # Leaving the editor deletes its only row, with the changes and the results.
    assert as_analyst.delete(f"/previews/{preview['id']}").status_code == 204
    assert _preview_jobs(engine) == []
    for path in ("", "/results"):
        assert as_analyst.get(f"/previews/{preview['id']}{path}").status_code == 404
    assert as_analyst.delete(f"/previews/{preview['id']}").status_code == 404


def test_only_its_owner_can_read_a_preview(
    app: Any,
    as_admin: TestClient,
    as_analyst: TestClient,
    as_viewer: TestClient,
    worker: Worker,
    ready: None,
    engine: Engine,
) -> None:
    preview = _start(as_analyst, STAFF)
    worker.run_until_idle()
    path = f"/previews/{preview['id']}"
    refused = as_viewer.post("/previews", json={"editor_id": EDITOR, "body": STAFF})
    assert refused.status_code == 403
    for other, status in ((as_admin, 404), (login(app, "analyst2"), 404), (as_viewer, 403)):
        assert other.get(path).status_code == status
        assert other.get(f"{path}/results").status_code == status
        assert other.delete(path).status_code == status
    signed_out = TestClient(app)
    assert signed_out.get(path).status_code == 401
    assert signed_out.post("/previews", json={}).status_code == 401
    # The same editor id of another user is another editor.
    _start(as_admin, STAFF)
    assert _get(as_analyst, preview)["status"] == "succeeded"
    assert len(_preview_jobs(engine)) == 2


def test_a_new_preview_replaces_the_one_of_the_same_editor(
    as_analyst: TestClient, worker: Worker, ready: None, engine: Engine
) -> None:
    waiting = _start(as_analyst, STAFF)
    finished = _start(as_analyst, STAFF)
    assert as_analyst.get(f"/previews/{waiting['id']}").status_code == 404
    assert worker.run_until_idle() == 1  # the replaced one is not computed
    other_tab = _start(as_analyst, CLOSED, editor_id=str(uuid.uuid4()))
    newest = _start(as_analyst, CLOSED)
    assert as_analyst.get(f"/previews/{finished['id']}").status_code == 404
    assert {str(j.id) for j in _preview_jobs(engine)} == {other_tab["id"], newest["id"]}


@pytest.mark.parametrize("replaced", [True, False])
def test_a_running_preview_stops_when_it_is_replaced_or_deleted(
    as_analyst: TestClient, worker: Worker, ready: None, engine: Engine, replaced: bool
) -> None:
    preview = _start(as_analyst, STAFF)
    execute = worker.handlers[PREVIEW_JOB_KIND]
    reached: list[float] = []
    new: list[str] = []

    def interrupted(ctx: JobContext, payload: Mapping[str, Any]) -> None:
        class Watched:
            job_id = ctx.job_id

            def progress(self, fraction: float) -> None:
                if not reached:
                    assert _get(as_analyst, preview)["status"] == "running"
                    if replaced:
                        new.append(_start(as_analyst, CLOSED)["id"])
                    else:
                        assert as_analyst.delete(f"/previews/{preview['id']}").status_code == 204
                reached.append(fraction)
                ctx.progress(fraction)

        execute(Watched(), payload)

    worker.handlers[PREVIEW_JOB_KIND] = interrupted
    assert worker.run_once()
    assert reached == [0.0]  # stopped at its next progress step
    assert [str(j.id) for j in _preview_jobs(engine)] == new
    worker.handlers[PREVIEW_JOB_KIND] = execute
    assert worker.run_until_idle() == len(new)
    assert [j.status for j in _preview_jobs(engine)] == ["succeeded"] * len(new)


def test_a_preview_deleted_after_its_last_step_stores_nothing(
    as_analyst: TestClient, worker: Worker, ready: None, engine: Engine
) -> None:
    preview = _start(as_analyst, STAFF)
    execute = worker.handlers[PREVIEW_JOB_KIND]

    def interrupted(ctx: JobContext, payload: Mapping[str, Any]) -> None:
        class Watched:
            job_id = ctx.job_id

            def progress(self, fraction: float) -> None:
                ctx.progress(fraction)
                if fraction == 1.0:
                    as_analyst.delete(f"/previews/{preview['id']}")

        execute(Watched(), payload)

    worker.handlers[PREVIEW_JOB_KIND] = interrupted
    assert worker.run_once()
    assert _preview_jobs(engine) == []


def test_a_preview_nobody_reads_is_deleted(
    as_analyst: TestClient, worker: Worker, ready: None, engine: Engine
) -> None:
    almost = PREVIEW_KEEP - timedelta(minutes=1)
    preview = _start(as_analyst, STAFF)
    assert preview["kept_minutes"] == 15
    _age(engine, almost)
    _get(as_analyst, preview)  # each read starts the time again, also while it waits
    _age(engine, almost)
    assert expire_previews(engine) == 0
    worker.run_until_idle()
    _age(engine, almost)
    _results(as_analyst, f"/previews/{preview['id']}")
    _age(engine, almost)
    assert expire_previews(engine) == 0
    _age(engine, timedelta(minutes=2))
    # Gone for its reader even before the worker's check, which then deletes it.
    assert as_analyst.get(f"/previews/{preview['id']}").status_code == 404
    assert expire_previews(engine) == 1
    assert _preview_jobs(engine) == []


def test_expiry_leaves_runs_alone(ready: None, engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE jobs SET created_at = now() - interval '1 year', "
                "heartbeat_at = now() - interval '1 year'"
            )
        )
    before = _counts(engine)
    assert expire_previews(engine) == 0
    assert _counts(engine) == before


def test_a_preview_of_a_killed_worker_fails_and_is_deleted(
    as_analyst: TestClient, worker: Worker, ready: None, engine: Engine, settings: Settings
) -> None:
    preview = _start(as_analyst, STAFF)
    assert worker.claim() is not None  # and then it is killed
    _age(engine, timedelta(minutes=5))
    assert _get(as_analyst, preview)["status"] == "running"  # a read does not renew its lease
    restarted = build_worker(settings, engine)
    assert restarted.fail_stale() == 1
    failed = _get(as_analyst, preview)
    assert failed["status"] == "failed"
    assert failed["error"].startswith("The preview stopped, because the worker (")
    results = as_analyst.get(f"/previews/{preview['id']}/results")
    assert results.status_code == 409
    assert restarted.run_until_idle() == 0
    _age(engine, PREVIEW_KEEP + timedelta(minutes=1))
    for _, tick in restarted.periodic:
        tick()
    assert _preview_jobs(engine) == []


def test_a_preview_of_a_stopped_worker_can_be_replaced(
    as_analyst: TestClient, worker: Worker, ready: None, engine: Engine
) -> None:
    def stopped(ctx: JobContext, payload: Mapping[str, Any]) -> None:
        raise WorkerStoppedError

    preview = _start(as_analyst, STAFF)
    worker.handlers[PREVIEW_JOB_KIND] = stopped
    with pytest.raises(WorkerStoppedError):
        worker.run_once()
    assert "The preview stopped" in _get(as_analyst, preview)["error"]
    again = _start(as_analyst, STAFF)
    assert [str(j.id) for j in _preview_jobs(engine)] == [again["id"]]


def test_a_preview_queued_before_an_update_is_refused(
    as_analyst: TestClient, ready: None, engine: Engine, settings: Settings
) -> None:
    preview = _start(as_analyst, STAFF)
    build_worker(settings.model_copy(update={"git_commit": "newer"}), engine).run_until_idle()
    failed = _get(as_analyst, preview)
    assert failed["status"] == "failed"
    assert "The platform was updated while the preview was waiting" in failed["error"]


@pytest.mark.parametrize(
    "body",
    [
        {"closed_edges": {"edge_ids": ["E-NONE"], "modes": ["car"]}, "rationing": "uniform"},
        {"capacity_changes": [{**STAFF["capacity_changes"][0], "facility_id": "F-NONE"}]},
    ],
)
def test_changes_that_do_not_resolve_are_refused_like_a_run(
    as_analyst: TestClient, worker: Worker, ready: None, engine: Engine, body: dict[str, Any]
) -> None:
    earlier = _start(as_analyst, STAFF)
    # A run of the same changes: saved while they resolved, then the feature is gone.
    saved = as_analyst.post(
        "/scenarios", json={"name": "X", "description": "", "visibility": "private", "body": STAFF}
    ).json()
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE scenario_versions SET body = CAST(:b AS jsonb) WHERE scenario_id = :s"),
            {"b": json.dumps(body), "s": saved["id"]},
        )
    run = as_analyst.post("/runs", json={"scenario_id": saved["id"]})
    refused = as_analyst.post("/previews", json={"editor_id": EDITOR, "body": body})
    assert (run.status_code, refused.status_code) == (422, 422)
    assert refused.json() == run.json()
    assert refused.json()["detail"]["problems"]
    assert _get(as_analyst, earlier)["status"] == "queued"  # a refusal replaces nothing


def test_a_malformed_preview_is_refused(as_analyst: TestClient, ready: None) -> None:
    for wrong in ({"body": {"unknown": 1}}, {"config": {"n_samples": 0}}, {"editor_id": "x"}):
        response = as_analyst.post("/previews", json={"editor_id": EDITOR, "body": STAFF, **wrong})
        assert response.status_code == 422, wrong


def test_a_preview_without_data_is_refused(as_analyst: TestClient) -> None:
    assert as_analyst.post("/previews", json={"editor_id": EDITOR, "body": {}}).status_code == 409


def test_a_drawn_seed_is_returned(as_analyst: TestClient, ready: None) -> None:
    preview = _start(as_analyst, STAFF, seed=None)
    assert isinstance(preview["seed"], int)
    assert _get(as_analyst, preview)["seed"] == preview["seed"]


def test_a_preview_on_data_without_a_parameter_set(
    as_analyst: TestClient, worker: Worker, ready: None, engine: Engine
) -> None:
    """``diagnostic-v0`` computes both situations itself; the preview keeps its values."""
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM data_records WHERE table_name LIKE 'parameter_%'"))
    preview = _start(as_analyst, CLOSED)
    worker.run_until_idle()
    preview = _get(as_analyst, preview)
    assert (preview["status"], preview["model_id"]) == ("succeeded", "diagnostic-v0")
    assert (preview["diagnostic"], preview["w_form"]) == (True, None)
    assert preview["current_situation_run_id"] is None
    saved = as_analyst.post("/scenarios", json=CLOSE_E02).json()
    run = as_analyst.post("/runs", json={"scenario_id": saved["id"], "seed": 1}).json()
    worker.run_until_idle()
    values = _results(as_analyst, f"/previews/{preview['id']}")
    of_run = _results(as_analyst, f"/runs/{run['id']}")
    assert values
    assert {k: [r[n] for n in VALUES] for k, r in values.items()} == {
        k: [r[n] for n in VALUES] for k, r in of_run.items()
    }
