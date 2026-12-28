"""The effect of a scenario, and how two chosen runs differ (ADR 0017, "Differences"; #43)."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pytest
from sqlalchemy import Engine, text

from solidaritynode_backend.config import get_settings
from solidaritynode_backend.orm import Run
from solidaritynode_backend.services.retention import expire_samples
from solidaritynode_backend.services.samples import read_samples
from tests.conftest import CLOSE_E02, import_version, make_earlier_run

STAFF: dict[str, Any] = {
    "name": "Staff +1 on F1",
    "visibility": "shared",
    "body": {
        "capacity_changes": [
            {
                "facility_id": "F1",
                "service_id": "S-HC",
                "capacity_input": "staff",
                "mode": "absolute",
                "amount": 1,
            }
        ]
    },
}
CELL = ("unit_id", "group_id", "service_id", "indicator")
EFFECT = (
    *("baseline", "baseline_low", "baseline_high", "changed_share"),
    *("difference", "difference_low", "difference_high"),
)


@pytest.fixture
def ready(as_admin: Any, worker: Any) -> str:
    """Demo data 1.0.0; the id of its Paper 1 baseline run (seed 1, 1,000 draws)."""
    outcome = import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    return str(outcome["baseline_run_id"])


def _run(client: Any, worker: Any, scenario: dict[str, Any], **body: Any) -> dict[str, Any]:
    saved = client.post("/scenarios", json=scenario).json()
    return _again(client, worker, saved["id"], **body)


def _again(client: Any, worker: Any, scenario_id: str, **body: Any) -> dict[str, Any]:
    started = client.post("/runs", json={"scenario_id": scenario_id, "seed": 1, **body})
    assert started.status_code in (200, 201), started.text
    worker.run_until_idle()
    run: dict[str, Any] = client.get(f"/runs/{started.json()['id']}").json()
    assert run["status"] == "succeeded", run["error"]
    return run


def _results(client: Any, run: Any, **params: str) -> dict[tuple[str, ...], dict[str, Any]]:
    run_id = run if isinstance(run, str) else run["id"]
    rows = client.get(f"/runs/{run_id}/results", params=params).json()
    return {tuple(r[k] for k in CELL): r for r in rows}


def _compare(client: Any, a: Any, b: Any = None) -> dict[str, Any]:
    params = {} if b is None else {"with": b if isinstance(b, str) else b["id"]}
    response = client.get(f"/runs/{a if isinstance(a, str) else a['id']}/compare", params=params)
    assert response.status_code == 200, response.text
    return dict(response.json())


def _cells(compared: dict[str, Any]) -> dict[tuple[str, ...], dict[str, Any]]:
    return {tuple(r[k] for k in CELL): r for r in compared["rows"]}


def _draws(engine: Engine, run: dict[str, Any] | str) -> dict[tuple[str, ...], Any]:
    run_id = run if isinstance(run, str) else run["id"]
    with engine.connect() as conn:
        path, sha = conn.execute(
            text("SELECT samples_path, samples_sha256 FROM runs WHERE id = :r"), {"r": run_id}
        ).one()
    frame = read_samples(path, sha, run_id).to_pandas()
    return {
        key: part["value"].to_numpy(dtype=np.float64)
        for key, part in frame.groupby(list(CELL), observed=True)
    }


def _expire(engine: Engine, settings: Any) -> None:
    expire_samples(engine, settings, now=datetime.now(UTC) + timedelta(days=31))


def test_a_scenario_run_stores_its_own_effect_draw_by_draw(
    as_analyst: Any, worker: Any, engine: Engine, settings: Any, ready: str
) -> None:
    run = _run(as_analyst, worker, CLOSE_E02)
    rows, before = _results(as_analyst, run), _results(as_analyst, ready)
    assert rows.keys() == before.keys()
    a, b = _draws(engine, run), _draws(engine, ready)
    apart = 0
    for key, r in rows.items():
        # The values without the scenario are those of the baseline run with the same settings.
        base = before[key]
        assert (r["baseline"], r["baseline_low"], r["baseline_high"]) == (
            base["median"],
            base["low"],
            base["high"],
        )
        d = a[key] - b[key]
        low, median, high = np.quantile(d, [0.05, 0.5, 0.95])
        assert r["difference_kind"] == "draws"
        assert (r["difference_low"], r["difference"], r["difference_high"]) == pytest.approx(
            (low, median, high), abs=1e-9
        )
        assert r["changed_share"] == pytest.approx(np.mean(np.abs(d) > 1e-9))
        assert r["changed"] == bool(np.any(np.abs(d) > 1e-9))
        apart += abs(r["difference"] - (r["median"] - r["baseline"])) > 1e-3
    assert apart > 0  # in general not the difference of the two medians
    # A unit that changes in fewer than half of the draws is changed, with a median of 0.
    rare = [r for r in rows.values() if r["changed"] and r["difference"] == 0]
    assert any(0 < r["changed_share"] < 0.5 for r in rare)
    chosen = {"group": rare[0]["group_id"], "service": rare[0]["service_id"]}
    params = {**chosen, "indicator": rare[0]["indicator"]}
    summary = as_analyst.get(f"/runs/{run['id']}/summary", params=params).json()
    listed = {c["unit_id"]: c for c in summary["changed"]}
    assert listed.keys() == {
        k[0] for k, r in _results(as_analyst, run, **params).items() if r["changed"]
    }
    assert listed[rare[0]["unit_id"]]["changed_share"] == rare[0]["changed_share"]

    # The difference and the count of changed units stay after the samples are deleted.
    _expire(engine, settings)
    assert as_analyst.get(f"/runs/{run['id']}").json()["samples_state"] == "deleted"
    assert _results(as_analyst, run) == rows
    assert as_analyst.get(f"/runs/{run['id']}/summary", params=params).json() == summary
    compared = _compare(as_analyst, run, ready)
    assert compared["not_paired"] == []
    assert {r["difference_kind"] for r in compared["rows"]} == {"draws"}


def test_the_total_is_summed_in_each_draw_before_the_difference(
    as_analyst: Any, worker: Any, engine: Engine, ready: str
) -> None:
    run = _run(as_analyst, worker, CLOSE_E02)
    totals = as_analyst.get(f"/runs/{run['id']}/totals").json()
    before = {
        (t["indicator"], t["group_id"], t["service_id"]): t
        for t in as_analyst.get(f"/runs/{ready}/totals").json()
    }
    a, b = _draws(engine, run), _draws(engine, ready)
    for t in totals:
        key = (t["group_id"], t["service_id"], t["indicator"])
        base = before[(t["indicator"], t["group_id"], t["service_id"])]
        assert (t["baseline"], t["baseline_low"], t["baseline_high"]) == (
            base["median"],
            base["low"],
            base["high"],
        )
        d = sum(v for k, v in a.items() if k[1:] == key) - sum(
            v for k, v in b.items() if k[1:] == key
        )
        assert (t["difference_low"], t["difference"], t["difference_high"]) == pytest.approx(
            tuple(np.quantile(d, [0.05, 0.5, 0.95])), abs=1e-9
        )
        assert t["difference_kind"] == "draws"
    # The current situation has no scenario, so no difference.
    assert all(t["difference"] is None and t["baseline"] is None for t in before.values())


def test_the_effect_follows_the_parameters_of_the_run_without_a_baseline_run(
    as_analyst: Any, worker: Any, engine: Engine, ready: str
) -> None:
    """UAT 2 and 3: another parameter set, then the comparison with the earlier baseline."""
    first = _run(as_analyst, worker, STAFF)
    with engine.begin() as conn:  # the time limit on foot, for everyone: 5 minutes less
        changed = conn.execute(
            text(
                "UPDATE data_records SET properties = properties || "
                """'{"low": "20", "most_likely": "25", "high": "30"}' """
                "WHERE table_name = 'parameter_values' AND properties->>'parameter' = 't0' "
                "AND properties->>'mode' = 'walk' AND coalesce(properties->>'group_id', '') = ''"
            )
        )
    assert changed.rowcount > 0
    second = _again(as_analyst, worker, first["scenario_id"])
    assert second["id"] != first["id"]
    assert second["parameter_set_sha256"] != first["parameter_set_sha256"]
    one, two = _results(as_analyst, first), _results(as_analyst, second)
    assert all(r["difference_kind"] == "draws" for r in two.values())
    assert any(two[k]["baseline"] != one[k]["baseline"] for k in one)

    compared = _compare(as_analyst, second)
    assert compared["run_b"]["id"] == ready
    assert compared["not_paired"] == ["parameter_set"]
    for r in compared["rows"]:
        assert r["difference_kind"] == "medians"
        assert r["difference"] == r["a"]["median"] - r["b"]["median"]
        assert (r["difference_low"], r["difference_high"], r["changed_share"]) == (None,) * 3


def test_a_scenario_without_changes_has_differences_of_0(
    as_analyst: Any, worker: Any, ready: str
) -> None:
    empty = {"name": "Nothing", "visibility": "shared", "body": {}}
    run = _run(as_analyst, worker, empty, seed=2)
    rows = _results(as_analyst, run)
    assert rows
    for r in rows.values():
        assert (r["difference"], r["difference_low"], r["difference_high"]) == (0, 0, 0)
        assert (r["baseline"], r["changed_share"], r["changed"]) == (r["median"], 0, False)
    totals = as_analyst.get(f"/runs/{run['id']}/totals").json()
    assert all(t["difference"] == 0 and t["baseline"] == t["median"] for t in totals)
    shares = as_analyst.get(f"/runs/{run['id']}/tables/effect_shares").json()
    assert shares
    assert all(r["difference"] == 0 for r in shares)
    # The run of the current situation has no scenario: no difference and no such tables.
    assert all(r[k] is None for r in _results(as_analyst, ready).values() for k in EFFECT)
    for name in ("effect_shares", "effect_facilities"):
        assert as_analyst.get(f"/runs/{ready}/tables/{name}").json() == []


def test_a_probability_is_the_difference_of_the_two_shares(
    as_analyst: Any, worker: Any, engine: Engine, ready: str
) -> None:
    run = _run(as_analyst, worker, CLOSE_E02)
    a, b = _draws(engine, run), _draws(engine, ready)
    high = [
        r
        for r in as_analyst.get(f"/runs/{run['id']}/tables/effect_shares").json()
        if (r["indicator"], r["state"]) == ("service_gap_state", "High")
    ]
    assert len(high) == 6 * 2 * 4  # core units × services × (ALL and three groups)
    for r in high:
        key = (r["unit_id"], r["group_id"], r["service_id"], "service_gap_ratio")
        shares = [float(np.mean(x[key] > 0.30)) for x in (a, b)]
        assert (r["share"], r["without"]) == pytest.approx(shares)
        assert r["difference"] == pytest.approx(shares[0] - shares[1])
    assert any(r["difference"] > 0 for r in high)


def test_two_scenarios_are_compared_draw_by_draw_while_their_samples_exist(
    as_analyst: Any, worker: Any, engine: Engine, settings: Any, ready: str
) -> None:
    a, b = _run(as_analyst, worker, CLOSE_E02), _run(as_analyst, worker, STAFF)
    compared = _compare(as_analyst, a, b)
    assert compared["not_paired"] == []
    draws_a, draws_b = _draws(engine, a), _draws(engine, b)
    for key, r in _cells(compared).items():
        d = draws_a[key] - draws_b[key]
        assert (r["difference_low"], r["difference"], r["difference_high"]) == pytest.approx(
            tuple(np.quantile(d, [0.05, 0.5, 0.95])), abs=1e-9
        )
        assert (r["difference_kind"], r["changed"]) == ("draws", r["changed_share"] > 0)

    _expire(engine, settings)
    later = _compare(as_analyst, a, b)
    assert later["not_paired"] == ["samples_deleted"]
    for r in later["rows"]:
        assert r["difference_kind"] == "medians"
        assert (r["difference_low"], r["difference_high"]) == (None, None)
    for run in (a, b):
        as_analyst.post(f"/runs/{run['id']}/samples/recompute")
    worker.run_until_idle()
    assert _compare(as_analyst, a, b)["rows"] == compared["rows"]


def test_a_damaged_samples_file_is_named(
    as_analyst: Any, worker: Any, engine: Engine, ready: str
) -> None:
    a, b = _run(as_analyst, worker, CLOSE_E02), _run(as_analyst, worker, STAFF)
    with engine.connect() as conn:
        path = conn.scalar(text("SELECT samples_path FROM runs WHERE id = :r"), {"r": b["id"]})
    with open(str(path), "ab") as handle:
        handle.write(b"x")
    assert _compare(as_analyst, a, b)["not_paired"] == ["samples_damaged"]


def test_the_order_of_the_runs_only_turns_the_difference_around(
    as_analyst: Any, worker: Any, ready: str
) -> None:
    run = _run(as_analyst, worker, CLOSE_E02)
    forward, back = _cells(_compare(as_analyst, run, ready)), _compare(as_analyst, ready, run)
    assert back["not_paired"] == []
    for key, r in _cells(back).items():
        f = forward[key]
        assert (r["difference"], r["difference_low"], r["difference_high"]) == (
            0 - f["difference"],
            0 - f["difference_high"],
            0 - f["difference_low"],
        )
        assert r["changed_share"] == f["changed_share"]
    # A run compared with itself, or with a run of the same content, does not differ.
    same = _compare(as_analyst, run, run)
    assert (same["not_paired"], {r["difference"] for r in same["rows"]}) == ([], {0})


def test_levels_that_are_not_symmetrical_are_read_from_the_draws(
    app: Any, as_admin: Any, as_analyst: Any, worker: Any, engine: Engine, settings: Any, ready: str
) -> None:
    levels = settings.model_copy(update={"result_interval_quantiles": "0.1,0.7"})
    app.dependency_overrides[get_settings] = lambda: levels
    scenario = as_admin.get(f"/runs/{ready}").json()["scenario_id"]
    baseline = _again(as_admin, worker, scenario)
    run = _run(as_analyst, worker, CLOSE_E02)
    a, b = _draws(engine, baseline), _draws(engine, run)
    back = _compare(as_analyst, baseline, run)
    assert back["not_paired"] == []
    for key, r in _cells(back).items():
        assert (r["difference_low"], r["difference"], r["difference_high"]) == pytest.approx(
            tuple(np.quantile(a[key] - b[key], [0.1, 0.5, 0.7])), abs=1e-9
        )
    _expire(engine, settings)
    assert _compare(as_analyst, baseline, run)["not_paired"] == ["samples_deleted"]
    assert _compare(as_analyst, run, baseline)["not_paired"] == []


def test_the_default_is_the_newest_baseline_with_the_same_settings(
    as_admin: Any, as_analyst: Any, worker: Any, ready: str
) -> None:
    run = _run(as_analyst, worker, CLOSE_E02)
    scenario = as_analyst.get(f"/runs/{ready}").json()["scenario_id"]
    newer = _again(as_admin, worker, scenario, seed=2)
    assert _compare(as_analyst, run)["run_b"]["id"] == ready
    chosen = _compare(as_analyst, run, newer)
    assert chosen["not_paired"] == ["seed"]
    # Without one with the same settings, the newest.
    other = _again(as_analyst, worker, run["scenario_id"], seed=5)
    compared = _compare(as_analyst, other)
    assert (compared["run_b"]["id"], compared["not_paired"]) == (newer["id"], ["seed"])


def test_an_earlier_run_keeps_the_difference_of_medians(
    as_analyst: Any, worker: Any, engine: Engine, ready: str
) -> None:
    run = _run(as_analyst, worker, CLOSE_E02)
    make_earlier_run(engine, run["id"])
    before = _results(as_analyst, ready)
    for key, r in _results(as_analyst, run).items():
        assert r["baseline"] == before[key]["median"]
        assert r["difference"] == r["median"] - r["baseline"]
        assert (r["difference_kind"], r["difference_low"]) == ("medians", None)
        assert r["changed"] == (abs(r["difference"]) > 1e-9)
    compared = _compare(as_analyst, run)
    assert compared["not_paired"] == ["earlier_run"]
    assert {r["difference_kind"] for r in compared["rows"]} == {"medians"}


def test_two_weight_forms_are_named(as_analyst: Any, worker: Any, ready: str) -> None:
    run = _run(as_analyst, worker, CLOSE_E02)
    cutoff = _again(as_analyst, worker, run["scenario_id"], config={"w_form": "cutoff"})
    assert all(r["difference_kind"] == "draws" for r in _results(as_analyst, cutoff).values())
    compared = _compare(as_analyst, cutoff, run)
    assert compared["not_paired"] == ["weight_form"]
    assert {r["difference_kind"] for r in compared["rows"]} == {"medians"}


def test_exact_values_have_an_exact_difference(as_analyst: Any, worker: Any, ready: str) -> None:
    run = _run(as_analyst, worker, CLOSE_E02)
    companion = as_analyst.get(f"/runs/{run['travel_times_run_id']}").json()
    walk = {"group": "G-OLD", "service": "S-HC", "indicator": "travel_time_walk_min"}
    a3 = _results(as_analyst, companion, **walk)[("A3", *walk.values())]
    assert (a3["difference_kind"], a3["difference_low"], a3["changed"]) == ("exact", None, True)
    assert a3["difference"] == pytest.approx(36.27, abs=0.01)
    other = _again(as_analyst, worker, run["scenario_id"], seed=9)
    later = as_analyst.get(f"/runs/{other['travel_times_run_id']}").json()
    compared = _compare(as_analyst, later)
    kinds = {r["indicator"]: r["difference_kind"] for r in compared["rows"]}
    assert (kinds["travel_time_walk_min"], kinds["diagnostic_noise"]) == ("exact", "medians")
    assert compared["not_paired"] == ["seed"]


def test_the_export_has_the_difference_with_its_interval_and_kind(
    as_analyst: Any, worker: Any, ready: str
) -> None:
    run = _run(as_analyst, worker, STAFF)
    response = as_analyst.get(f"/runs/{run['id']}/export")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        header, first, *_ = archive.read("results.csv").decode().splitlines()
        names = set(archive.namelist())
        meta = json.loads(archive.read("metadata.json"))
        totals = archive.read("municipality_totals.csv").decode().splitlines()[0].split(",")
    row = dict(zip(header.split(","), first.split(","), strict=True))
    stored = _results(as_analyst, run)[tuple(row[k] for k in CELL)]
    for name in EFFECT:
        assert float(row[name]) == stored[name]
    assert row["difference_kind"] == "draws"
    assert {"effect_shares.csv", "effect_facilities.csv"} <= names
    assert set(EFFECT) <= set(totals)
    assert "difference" in meta["statistics"]
    gpkg = as_analyst.get(f"/runs/{run['id']}/export", params={"format": "gpkg"})
    assert gpkg.status_code == 200


def test_the_columns_are_empty_for_a_run_of_the_current_situation(db: Any, ready: str) -> None:
    run = db.get(Run, ready)
    assert "scenario_effect" not in run.diagnostics
