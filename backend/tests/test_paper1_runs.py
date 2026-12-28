"""Runs of the Paper 1 model (#72; Spec 01 R32, §8.2, §8.3; ADR 0017, ADR 0021).

Import → two baseline runs (Paper 1 and diagnostic) → results stored; the run records the
parameter-set version, its SHA-256 and ``P1W``; a scenario with changes keeps the diagnostic
model and is compared with the diagnostic baseline; runs of different models are not compared.
"""

from __future__ import annotations

import io
import json
import math
import shutil
import sqlite3
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest
from solidaritynode_core.model.messages import message
from solidaritynode_core.uncertainty import ParameterSetSampler
from solidaritynode_core.uncertainty.sampling import KEY_COLUMNS
from sqlalchemy import text

from solidaritynode_backend.services import runs as runs_service
from solidaritynode_backend.services.packages import import_package, read_package
from solidaritynode_backend.services.parameter_set import parameter_set_sha256
from solidaritynode_backend.services.retention import expire_samples
from solidaritynode_backend.services.samples import file_sha256
from tests.conftest import CLOSE_E02, PACKAGES, import_version, make_earlier_run, travel_times_run


def _baselines(client) -> dict[str, dict]:  # type: ignore[no-untyped-def,type-arg]
    runs = client.get("/runs", params={"baseline": True}).json()
    return {r["model_id"]: r for r in runs}


def test_import_runs_the_baseline_with_paper1(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    outcome = import_version(as_admin, "1.0.0")
    assert worker.run_until_idle() == 2
    baselines = _baselines(as_analyst)
    assert set(baselines) == {"paper1-service-gap", "diagnostic-v0"}
    main = as_analyst.get(f"/runs/{outcome['baseline_run_id']}").json()
    assert main["id"] == baselines["paper1-service-gap"]["id"]
    assert (main["status"], main["model_version"]) == ("succeeded", "0.16.0")
    assert main["diagnostic"] is False
    assert main["all_residents"] is True
    assert main["parameter_set_version"] == "demo-study-area-a 1.0.0+local.0"
    assert len(main["parameter_set_sha256"]) == 64
    assert main["reference_period"] == "P1W"
    assert {i["id"] for i in main["indicators"]} == {
        "estimated_demand",
        "supply",
        "service_gap",
        "service_gap_ratio",
        "service_gap_car",
        "service_gap_no_car",
        "accessibility_walk",
        "accessibility_car",
        "accessibility_staff",
    }
    rows = as_analyst.get(
        f"/runs/{main['id']}/results",
        params={"group": "ALL", "service": "S-SD", "indicator": "service_gap"},
    ).json()
    assert {r["unit_id"] for r in rows} == {"A1", "A2", "A3", "A4", "A5", "A6"}  # core only
    a1 = next(r for r in rows if r["unit_id"] == "A1")
    assert a1["low"] <= a1["median"] <= a1["high"]
    assert a1["low"] < a1["high"]  # an interval from the draws
    coverage = as_analyst.get(
        f"/runs/{main['id']}/results",
        params={"group": "ALL", "service": "S-SD", "indicator": "accessibility_walk"},
    ).json()
    assert {r["unit_id"] for r in coverage} == {"A1", "A2", "A3", "A4", "A5", "A6"}
    facilities = as_analyst.get(f"/runs/{main['id']}/tables/facility_coverage").json()
    assert {(r["facility_id"], r["service_id"]) for r in facilities} == {
        ("F1", "S-HC"),
        ("F3", "S-HC"),
        ("F1", "S-SD"),
        ("F2", "S-SD"),
    }
    assert all(r["low"] <= r["median"] <= r["high"] for r in facilities)
    categories = as_analyst.get(f"/runs/{main['id']}/tables/coverage_categories").json()
    assert {r["indicator"] for r in categories} == {
        "accessibility_walk",
        "accessibility_car",
        "accessibility_staff",
    }
    assert all(r["category"] in ("below_70", "70_to_90", "at_least_90") for r in categories)
    nearest = as_analyst.get(f"/runs/{main['id']}/tables/nearest_facility").json()
    assert len(nearest) == 6 * 2 * 2  # core units × services × modes
    diagnostic = baselines["diagnostic-v0"]
    assert diagnostic["parameter_set_version"] is None
    assert diagnostic["all_residents"] is False


def test_the_run_record_hash_follows_the_parameter_set() -> None:
    """ADR 0021: the hash covers what is drawn, not the source, level, note or unit."""
    values = [
        {"parameter": "t0", "mode": "walk", "family": "pert", "low": "20", "most_likely": "30"},
    ]
    services = [{"service_id": "S", "who_travels": "residents", "visit_length_min": "30"}]
    base = parameter_set_sha256(values, services)
    described = [{**values[0], "source": "another source", "note": "checked", "unit": "minutes"}]
    assert parameter_set_sha256(described, services) == base
    assert parameter_set_sha256([{**values[0], "most_likely": "31"}], services) != base


def test_scenarios_with_changes_run_paper1_with_a_diagnostic_companion(
    as_admin, as_analyst, worker
) -> None:  # type: ignore[no-untyped-def]
    """#78: the changes take effect in Paper 1; the companion gives the travel times."""
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    run = as_analyst.post("/runs", json={"scenario_id": sid, "seed": 3}).json()
    assert run["model_id"] == "paper1-service-gap"
    assert run["parameter_set_version"] == "demo-study-area-a 1.0.0+local.0"
    companion = as_analyst.get(f"/runs/{run['travel_times_run_id']}").json()
    assert companion["model_id"] == "diagnostic-v0"
    assert companion["travel_times_run_id"] is None
    assert worker.run_until_idle() == 2
    done = as_analyst.get(f"/runs/{run['id']}").json()
    assert done["status"] == "succeeded", done["error"]
    assert done["diagnostics"]["closed_edges"] == ["E02"]

    # Compared with the Paper 1 baseline on the same draws, with intervals (R28).
    compared = as_analyst.get(f"/runs/{run['id']}/compare").json()
    assert compared["run_b"]["model_id"] == "paper1-service-gap"
    assert compared["run_b"]["is_baseline"] is True
    gap = [r for r in compared["rows"] if r["indicator"] == "service_gap"]
    assert gap
    assert all(r["a"]["low"] is not None and r["a"]["high"] is not None for r in gap)
    assert any(r["difference"] != 0 for r in gap)

    # The companion compares with the diagnostic baseline, never across models.
    diag = as_analyst.get(f"/runs/{companion['id']}/compare").json()
    assert diag["run_b"]["model_id"] == "diagnostic-v0"
    paper1 = _baselines(as_analyst)["paper1-service-gap"]
    refused = as_analyst.get(f"/runs/{companion['id']}/compare", params={"with": paper1["id"]})
    assert refused.status_code == 409
    assert "different models" in refused.json()["detail"]


def test_staff_plus_one_lowers_the_home_care_gap(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    """UAT of #78: "Staff +1 on F1" raises F1's staff hours from 130 to 162.5 (KA-5)."""
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    body = {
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
    sid = as_analyst.post(
        "/scenarios", json={"name": "Staff +1 on F1", "visibility": "shared", "body": body}
    ).json()["id"]
    run = as_analyst.post("/runs", json={"scenario_id": sid, "seed": 3}).json()
    worker.run_until_idle()
    done = as_analyst.get(f"/runs/{run['id']}").json()
    assert done["status"] == "succeeded", done["error"]
    assert done["diagnostics"]["scenario_changes"] == [
        "F1: S-HC staff 4 -> 5",
        "F1: S-HC staff_hours 130 -> 162.5",
    ]
    compared = as_analyst.get(f"/runs/{run['id']}/compare").json()
    home_care = [
        r for r in compared["rows"] if r["indicator"] == "service_gap" and r["service_id"] == "S-HC"
    ]
    assert all(r["difference"] <= 1e-9 for r in home_care)
    assert any(r["difference"] < 0 for r in home_care)


def test_a_new_facility_needs_the_source_level_of_each_input(as_analyst) -> None:  # type: ignore[no-untyped-def]
    body = {
        "new_facilities": [
            {
                "facility_id": "F-NEW",
                "name": "New desk",
                "facility_type": "service_desk",
                "node_id": "N-A5",
                "services": [{"service_id": "S-SD", "places": 5}],
            }
        ]
    }
    response = as_analyst.post(
        "/scenarios", json={"name": "New desk", "visibility": "shared", "body": body}
    )
    assert response.status_code == 422
    assert "places needs its source level" in response.text


def test_a_rerun_of_the_current_situation_uses_paper1(as_admin, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    paper1 = _baselines(as_admin)["paper1-service-gap"]
    again = as_admin.post(
        "/runs", json={"scenario_id": paper1["scenario_id"], "seed": paper1["seed"]}
    ).json()
    assert again["model_id"] == "paper1-service-gap"
    assert again["id"] == paper1["id"]  # same inputs: the earlier run is reused
    assert again["reused"] is True


def test_export_carries_the_parameter_set(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    paper1 = _baselines(as_analyst)["paper1-service-gap"]
    data = as_analyst.get(f"/runs/{paper1['id']}/export", params={"format": "csv"}).content
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        meta = json.loads(archive.read("metadata.json"))
        assert "capacity.csv" in archive.namelist()
    assert meta["parameter_set_version"] == "demo-study-area-a 1.0.0+local.0"
    assert meta["reference_period"] == "P1W"
    assert len(meta["parameter_set"]["values"]) == 48
    assert {r["service_id"] for r in meta["parameter_set"]["services"]} == {"S-HC", "S-SD"}


def test_the_scenario_list_links_to_the_paper1_baseline(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    paper1 = _baselines(as_analyst)["paper1-service-gap"]
    baseline = next(s for s in as_analyst.get("/scenarios").json() if s["is_baseline"])
    assert baseline["latest_run"]["id"] == paper1["id"]


def _inputs(settings, run_id: str) -> Path:  # type: ignore[no-untyped-def]
    return Path(settings.results_dir) / "runs" / run_id / "inputs.parquet"


def test_the_run_stores_the_draws_of_every_input(as_admin, as_analyst, worker, settings) -> None:  # type: ignore[no-untyped-def]
    """R26 (#75): inputs.parquet holds draw i of every parameter row, as the run used it."""
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    run = _baselines(as_analyst)["paper1-service-gap"]
    path = _inputs(settings, run["id"])
    assert file_sha256(path) == run["inputs_sha256"]
    table = pq.read_table(path).to_pylist()
    n = run["config"]["n_samples"]
    rows = [
        {k: str(v) for k, v in r.items()}
        for r in read_package(PACKAGES / "demo-1.0.0").records["parameter_values"]
    ]
    expected = ParameterSetSampler.from_csv(rows).sample(n, run["seed"])
    assert len(table) == len(expected.rows) * n
    by_label: dict[str, list[float]] = {}
    for r in table:
        key = {c: r[c] for c in KEY_COLUMNS if r[c]}
        label = "|".join([r["parameter"], *(f"{c}={key[c]}" for c in KEY_COLUMNS if c in key)])
        by_label.setdefault(label, []).append((r["sample"], r["value"]))  # type: ignore[arg-type]
    for row in expected.rows:
        got = [v for _, v in sorted(by_label[row.label])]
        assert np.array_equal(np.asarray(got), expected.draws[row.label]), row.label
    diagnostic = _baselines(as_analyst)["diagnostic-v0"]
    assert diagnostic["inputs_sha256"] is None
    assert not _inputs(settings, diagnostic["id"]).exists()


def test_input_draws_are_exported_expired_and_recomputed_with_the_samples(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, worker, settings, engine
) -> None:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    run = _baselines(as_analyst)["paper1-service-gap"]
    export = as_analyst.get(f"/runs/{run['id']}/export", params={"samples": "true"})
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        assert archive.read("inputs.parquet") == _inputs(settings, run["id"]).read_bytes()

    expire_samples(engine, settings, now=datetime.now(UTC) + timedelta(days=31))
    assert not _inputs(settings, run["id"]).exists()
    assert as_analyst.post(f"/runs/{run['id']}/samples/recompute").status_code == 200
    worker.run_until_idle()
    assert file_sha256(_inputs(settings, run["id"])) == run["inputs_sha256"]


def test_a_new_facility_must_give_the_inputs_its_service_uses(as_admin, as_analyst) -> None:  # type: ignore[no-untyped-def]
    """The social services desk uses staff hours and opening hours (services.csv; R15)."""
    import_version(as_admin, "1.0.0")
    service = {"service_id": "S-SD", "opening_hours_week": 40, "hours_source": "regulatory"}
    body = {
        "new_facilities": [
            {
                "facility_id": "F-NEW",
                "name": "New desk",
                "facility_type": "service_desk",
                "node_id": "N-A5",
                "services": [service],
            }
        ]
    }
    checked = as_analyst.post(
        "/scenarios/validate", json={"name": "New desk", "visibility": "shared", "body": body}
    ).json()
    assert checked["problems"] == [
        "new facility F-NEW, S-SD: give the staff hours per week, which the service uses"
    ]
    service.update({"staff_hours_week": 60, "staff_source": "expert"})
    checked = as_analyst.post(
        "/scenarios/validate", json={"name": "New desk", "visibility": "shared", "body": body}
    ).json()
    assert checked["valid"] is True


def test_the_baseline_checks_whether_the_buffer_is_enough(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    """#198, R3a: the manifest's 45-minute limit and 3/4 of it; on the demo the same units."""
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    run = _baselines(as_analyst)["paper1-service-gap"]
    summary = as_analyst.get(f"/runs/{run['id']}").json()["diagnostics"]["edge_effect_test"]
    assert (summary["limit_min"], summary["smaller_limit_min"]) == (45.0, 33.75)
    assert summary["sufficient"] is True
    rows = as_analyst.get(f"/runs/{run['id']}/tables/edge_effect_test").json()
    assert {r["service_id"] for r in rows} == {"S-HC", "S-SD"}
    assert all(r["low"] <= r["median"] <= r["high"] for r in rows)


def test_a5_has_two_origins_and_their_gaps(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    """#194, R13a: the package's origins reach the run; A5's gap is split by origin."""
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    run = _baselines(as_analyst)["paper1-service-gap"]
    rows = as_analyst.get(f"/runs/{run['id']}/tables/origin_gaps").json()
    a5 = [r for r in rows if (r["group_id"], r["service_id"]) == ("ALL", "S-SD")]
    assert {r["origin_id"]: r["population_share"] for r in a5} == {"A5-1": 0.8, "A5-2": 0.2}
    assert {r["unit_id"] for r in rows} == {"A5"}  # only units with several origins
    hamlet = next(r for r in a5 if r["origin_id"] == "A5-2")
    assert hamlet["gap_share_median"] > hamlet["population_share"]  # more gap than residents
    nearest = as_analyst.get(f"/runs/{run['id']}/tables/nearest_facility").json()
    walk = next(
        r for r in nearest if (r["unit_id"], r["service_id"], r["mode"]) == ("A5", "S-SD", "walk")
    )
    # The hamlet (20 %) reaches no desk on foot within the drawn T0 in most draws.
    assert 0.1 < walk["beyond_share"] <= 0.2


GAP = {"group": "ALL", "service": "S-HC", "indicator": "service_gap"}


@pytest.mark.parametrize("earlier", [False, True])
def test_the_run_page_and_the_comparison_agree_on_the_values_without_the_scenario(
    as_admin, as_analyst, worker, engine, earlier
) -> None:  # type: ignore[no-untyped-def]
    """#356, #43: same value without the scenario and same difference, for every row of the run.

    A run made before 0.16.0 takes them from a run of the current situation.
    """
    outcome = import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    run = as_analyst.post("/runs", json={"scenario_id": sid, "seed": 1}).json()
    worker.run_until_idle()
    if earlier:
        make_earlier_run(engine, run["id"])

    def check() -> str:
        compared = as_analyst.get(f"/runs/{run['id']}/compare").json()
        key = ("unit_id", "group_id", "service_id", "indicator")
        other = {tuple(r[k] for k in key): r for r in compared["rows"]}
        rows = as_analyst.get(f"/runs/{run['id']}/results").json()
        assert len(rows) == len(other) > 0
        for r in rows:
            c = other[tuple(r[k] for k in key)]
            assert (r["baseline"], r["baseline_low"], r["baseline_high"]) == (
                c["b"]["median"],
                c["b"]["low"],
                c["b"]["high"],
            )
            for name in ("difference", "difference_low", "difference_high", "changed"):
                assert r[name] == c[name]
            assert (
                r["difference_kind"] == c["difference_kind"] == ("medians" if earlier else "draws")
            )

        gap = as_analyst.get(f"/runs/{run['id']}/results", params=GAP).json()
        assert {r["unit_id"] for r in gap} == {"A1", "A2", "A3", "A4", "A5", "A6"}
        if earlier:
            assert all(r["difference"] == r["median"] - r["baseline"] for r in gap)
        assert all(r["baseline_low"] <= r["baseline"] <= r["baseline_high"] for r in gap)

        # The sentence counts the units that change, with both ranges.
        summary = as_analyst.get(f"/runs/{run['id']}/summary", params=GAP).json()
        changed = {r["unit_id"]: r for r in gap if r["changed"]}
        assert "A3" in changed
        assert {c["unit_id"] for c in summary["changed"]} == set(changed)
        assert summary["unchanged"] == 6 - len(changed)
        assert summary["without_baseline"] == 0
        for c in summary["changed"]:
            r = changed[c["unit_id"]]
            assert (c["before"], c["before_low"], c["before_high"]) == (
                r["baseline"],
                r["baseline_low"],
                r["baseline_high"],
            )
            assert (c["after"], c["after_low"], c["after_high"]) == (
                r["median"],
                r["low"],
                r["high"],
            )
        return str(compared["run_b"]["id"])

    assert check() == outcome["baseline_run_id"]

    # A newer run of the current situation with another seed changes nothing: both keep to the
    # run with the same settings (#43).
    baseline = as_analyst.get(f"/runs/{outcome['baseline_run_id']}").json()
    again = as_admin.post("/runs", json={"scenario_id": baseline["scenario_id"], "seed": 2}).json()
    worker.run_until_idle()
    assert check() == baseline["id"] != again["id"]

    # A run of the current situation has no scenario to compare with.
    rows = as_analyst.get(f"/runs/{again['id']}/results", params=GAP).json()
    assert all(r["baseline"] is None and r["difference"] is None for r in rows)


def test_without_a_baseline_run_an_earlier_run_has_no_values_without_the_scenario(
    as_admin, as_analyst, worker, engine
) -> None:  # type: ignore[no-untyped-def]
    outcome = import_version(as_admin, "1.0.0")
    assert as_admin.post(f"/runs/{outcome['baseline_run_id']}/cancel").status_code == 200
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    run = as_analyst.post("/runs", json={"scenario_id": sid, "seed": 1}).json()
    worker.run_until_idle()
    assert as_analyst.get(f"/runs/{run['id']}/compare").status_code == 409
    # The run needs no other run for its own effect (#43).
    rows = as_analyst.get(f"/runs/{run['id']}/results", params=GAP).json()
    assert all(r["difference_kind"] == "draws" for r in rows)
    make_earlier_run(engine, run["id"])
    rows = as_analyst.get(f"/runs/{run['id']}/results", params=GAP).json()
    assert len(rows) == 6
    assert all(r["median"] is not None for r in rows)
    assert all(r["baseline"] is None and r["difference"] is None for r in rows)
    summary = as_analyst.get(f"/runs/{run['id']}/summary", params=GAP).json()
    assert (summary["units"], summary["without_baseline"]) == (6, 6)
    assert (summary["changed"], summary["unchanged"]) == ([], 0)


def test_the_plain_cutoff_is_recorded_hashed_and_reaches_the_model(
    as_admin, as_analyst, worker
) -> None:  # type: ignore[no-untyped-def]
    """#81: the option enters the input hash, the model uses it, and the results differ."""
    outcome = import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    gaussian = as_analyst.get(f"/runs/{outcome['baseline_run_id']}").json()
    assert gaussian["w_form"] == gaussian["config"]["w_form"] == "gaussian"
    assert gaussian["diagnostics"]["weight_form"] == "gaussian"
    body = {"scenario_id": gaussian["scenario_id"], "seed": gaussian["seed"]}

    started = as_analyst.post("/runs", json={**body, "config": {"w_form": "cutoff"}})
    assert started.status_code == 201  # not the Gaussian run: another input hash
    cutoff = started.json()
    assert cutoff["input_hash"] != gaussian["input_hash"]
    assert cutoff["w_form"] == cutoff["config"]["w_form"] == "cutoff"
    assert worker.run_until_idle() == 1
    done = as_analyst.get(f"/runs/{cutoff['id']}").json()
    assert done["status"] == "succeeded", done["error"]
    assert done["diagnostics"]["weight_form"] == "cutoff"

    # Same draws: the comparison with the Gaussian run shows the form alone (OQ-43).
    compared = as_analyst.get(f"/runs/{cutoff['id']}/compare").json()
    assert compared["run_b"]["id"] == gaussian["id"]
    assert compared["other_differences"] == []
    rows = [r for r in compared["rows"] if r["group_id"] == "ALL" and r["service_id"] == "S-SD"]
    demand = [r for r in rows if r["indicator"] == "estimated_demand"]
    assert demand
    assert all(r["difference"] == 0 for r in demand)
    car = {r["unit_id"]: r for r in rows if r["indicator"] == "accessibility_car"}
    assert car["A4"]["difference"] > 0  # far by car: the curve gives it a low weight

    # The export names the form; asking again for either form reuses its own run.
    archive = zipfile.ZipFile(io.BytesIO(as_analyst.get(f"/runs/{cutoff['id']}/export").content))
    assert json.loads(archive.read("metadata.json"))["w_form"] == "cutoff"
    again = as_analyst.post("/runs", json={**body, "config": {"w_form": "cutoff"}})
    assert (again.status_code, again.json()["id"]) == (200, cutoff["id"])
    assert as_analyst.post("/runs", json=body).json()["id"] == gaussian["id"]
    assert as_analyst.post("/runs", json={**body, "config": {"w_form": "x"}}).status_code == 422


def test_the_comparison_of_two_forms_names_what_else_differs(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    """#81: a difference is put down to the form only when nothing else differs (R10, OQ-43)."""
    outcome = import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    first = as_analyst.get(f"/runs/{outcome['baseline_run_id']}").json()
    body = {"scenario_id": first["scenario_id"], "seed": first["seed"]}
    cutoff_body = {**body, "config": {"w_form": "cutoff"}}

    def start(request: dict[str, object]) -> str:
        run = as_analyst.post("/runs", json=request)
        assert run.status_code == 201, run.text
        worker.run_until_idle()
        return str(run.json()["id"])

    def compare(run_id: str, other: str | None = None) -> tuple[str, list[str]]:
        params = {"with": other} if other else {}
        out = as_analyst.get(f"/runs/{run_id}/compare", params=params).json()
        return out["run_b"]["id"], out["other_differences"]

    # A newer Gaussian run with another seed and number of draws does not replace the matching one.
    cutoff = start(cutoff_body)
    newer = start({**body, "seed": 7, "config": {"n_samples": 500}})
    assert compare(cutoff) == (first["id"], [])
    assert compare(cutoff, newer) == (newer, ["seed", "n_samples"])

    # After a local override the new cut-off run draws from another set than every Gaussian run.
    rows = as_analyst.get("/parameter-set").json()["values"]
    t0 = next(r for r in rows if r["key"] == {"group_id": "G-OLD", "mode": "walk"})["effective"]
    override = {"kind": "values", "row": {**t0, "high": "25", "source": "test"}}
    saved = as_analyst.post("/parameter-set/overrides", json={"overrides": [override], "note": ""})
    assert saved.status_code == 201, saved.text
    changed = start(cutoff_body)
    assert compare(changed, first["id"]) == (first["id"], ["parameter_set"])
    assert compare(changed) == (newer, ["parameter_set", "seed", "n_samples"])
    # A Gaussian run with the set now in use makes the pair complete; the first pair stays.
    current = start(body)
    assert compare(changed) == (current, [])
    assert compare(cutoff) == (first["id"], [])


def test_a_cutoff_run_never_stands_for_the_current_situation(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    """#81: scenario runs are compared with the current situation of their own weight form."""
    outcome = import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    baseline = as_analyst.get(f"/runs/{outcome['baseline_run_id']}").json()
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    cutoff_config = {"seed": 1, "config": {"w_form": "cutoff"}}
    plain = as_analyst.post("/runs", json={"scenario_id": sid, "seed": 1}).json()
    worker.run_until_idle()
    cut = as_analyst.post("/runs", json={"scenario_id": sid, **cutoff_config}).json()
    # The companion has no access weight, so both share it.
    assert cut["travel_times_run_id"] == plain["travel_times_run_id"]
    companion = as_analyst.get(f"/runs/{cut['travel_times_run_id']}").json()
    assert companion["w_form"] is None
    assert "w_form" not in companion["config"]
    worker.run_until_idle()

    # No cut-off run of the current situation yet: nothing to compare with, but the run has its
    # own values without the scenario, in its own form (#43).
    refused = as_analyst.get(f"/runs/{cut['id']}/compare")
    assert refused.status_code == 409
    assert "plain cut-off" in refused.json()["detail"]
    own = as_analyst.get(f"/runs/{cut['id']}/results", params=GAP).json()

    current = as_analyst.post(
        "/runs", json={"scenario_id": baseline["scenario_id"], **cutoff_config}
    ).json()
    worker.run_until_idle()
    for run, expected in ((cut, current), (plain, baseline), (current, baseline)):
        b = as_analyst.get(f"/runs/{run['id']}/compare").json()["run_b"]
        assert b["id"] == expected["id"]
    rows = as_analyst.get(f"/runs/{plain['id']}/results", params=GAP).json()
    for scenario_rows, of_form in ((rows, baseline), (own, current)):
        values = as_analyst.get(f"/runs/{of_form['id']}/results", params=GAP).json()
        assert [r["baseline"] for r in scenario_rows] == [r["median"] for r in values]

    # Two forms are compared only for the same scenario, never together with another change.
    same = as_analyst.get(f"/runs/{cut['id']}/compare", params={"with": plain["id"]})
    assert same.status_code == 200
    mixed = as_analyst.get(f"/runs/{cut['id']}/compare", params={"with": baseline["id"]})
    assert mixed.status_code == 409
    assert "forms of the access weight" in mixed.json()["detail"]


def test_a_run_recorded_before_the_option_counts_as_gaussian(
    as_admin, as_analyst, worker, db
) -> None:  # type: ignore[no-untyped-def]
    outcome = import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    db.execute(
        text("UPDATE runs SET config = (config::jsonb - 'w_form') WHERE id = :r"),
        {"r": outcome["baseline_run_id"]},
    )
    db.commit()
    run = as_analyst.get(f"/runs/{outcome['baseline_run_id']}").json()
    assert "w_form" not in run["config"]
    assert run["w_form"] == "gaussian"
    b = as_analyst.get(f"/runs/{run['id']}/compare").json()["run_b"]
    assert b["id"] == run["id"]


def test_the_plain_cutoff_needs_a_model_with_access_weights(
    as_admin, as_analyst, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    """Data without a parameter set run the diagnostic model, which has no access weight."""
    import_version(as_admin, "1.0.0")
    monkeypatch.setattr(runs_service, "choose_model", lambda *_: "diagnostic-v0")
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    refused = as_analyst.post("/runs", json={"scenario_id": sid, "config": {"w_form": "cutoff"}})
    assert refused.status_code == 422
    assert "no access weight" in refused.json()["detail"]["problems"][0]
    plain = as_analyst.post("/runs", json={"scenario_id": sid, "config": {"w_form": "gaussian"}})
    assert plain.status_code == 201
    assert "w_form" not in plain.json()["config"]


def test_a_package_without_the_residents_of_a_unit_fails_in_words(  # type: ignore[no-untyped-def]
    as_analyst, db, settings, worker, tmp_path
) -> None:
    """#309: the baseline run names the unit and the table, without an exception name."""
    pkg = tmp_path / "package"
    shutil.copytree(PACKAGES / "demo-1.0.0", pkg)
    table = pkg / "tables" / "total_population.csv"
    table.write_text(table.read_text().replace("A1,1450\n", ""))
    manifest = json.loads((pkg / "manifest.json").read_text())
    for entry in manifest["files"]:
        if entry["path"] == "tables/total_population.csv":
            entry["sha256"] = file_sha256(table)
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    outcome = import_package(db, settings, read_package(pkg), None)
    db.commit()
    worker.run_until_idle()
    run = as_analyst.get(f"/runs/{outcome.baseline_run_id}").json()
    assert (run["model_id"], run["status"]) == ("paper1-service-gap", "failed")
    assert run["error"] == message("input.no_total_population", count=1, units="A1")


def test_a_run_records_the_slope_and_says_when_roads_count_as_flat(  # type: ignore[no-untyped-def]
    as_admin, as_analyst, db, settings, worker, tmp_path
) -> None:
    """#93, OQ-36: with the demo every walking road has a slope; without the column all are flat."""
    with_slope = import_version(as_admin, "1.0.0")
    pkg = tmp_path / "package"
    shutil.copytree(PACKAGES / "demo-1.1.0", pkg)
    with sqlite3.connect(pkg / "layers.gpkg") as layers:
        layers.execute("ALTER TABLE network_edges DROP COLUMN slope_pct")
    manifest = json.loads((pkg / "manifest.json").read_text())
    for entry in manifest["files"]:
        if entry["path"] == "layers.gpkg":
            entry["sha256"] = file_sha256(pkg / "layers.gpkg")
    (pkg / "manifest.json").write_text(json.dumps(manifest))
    flat = import_package(db, settings, read_package(pkg), None)
    db.commit()
    worker.run_until_idle()

    def slope(run_id: object) -> tuple[dict[str, object], dict[str, float]]:
        run = as_analyst.get(f"/runs/{run_id}").json()
        assert run["status"] == "succeeded"
        rows = as_analyst.get(f"/runs/{run_id}/tables/nearest_facility").json()
        a6 = next(
            r for r in rows if (r["unit_id"], r["service_id"], r["mode"]) == ("A6", "S-SD", "walk")
        )
        return run["diagnostics"]["walking_slope"], a6

    record, a6 = slope(with_slope["baseline_run_id"])
    assert record == {"function": "tobler1993", "walking_edges": 19, "without_slope": 0}
    assert (a6["outward_min"], a6["return_min"]) == pytest.approx((5.594, 7.939), abs=1e-3)
    record, a6 = slope(flat.baseline_run_id)
    assert record == {"function": "tobler1993", "walking_edges": 19, "without_slope": 19}
    assert (a6["outward_min"], a6["return_min"]) == (6.0, 6.0)


def test_a_new_walking_road_takes_the_slope_of_its_nodes(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    """#93, OQ-36: a road from the hill village A4 (260 m) down to A1 (40 m), 2 km in a straight
    line: 11 %. Its 24 min on flat ground are 24.85 down; F3 is 500 m further, 1 % up, 6.21 min.
    """
    import_version(as_admin, "1.0.0")
    road = {
        "edge_id": "E-NEW",
        "from_node_id": "N-A4",
        "to_node_id": "N-A1",
        "travel_time_min": {"walk": 24.0},
    }
    created = as_analyst.post(
        "/scenarios",
        json={
            "name": "New road",
            "visibility": "shared",
            "body": {"network_changes": {"new_edges": [road]}},
        },
    )
    assert created.status_code == 201, created.text
    run = travel_times_run(as_analyst, {"scenario_id": created.json()["id"]})
    worker.run_until_idle()
    times = {
        (r["unit_id"], r["facility_id"], r["mode"]): r["after_min"]
        for r in as_analyst.get(f"/runs/{run['id']}/tables/travel_times").json()
    }
    down = 24 * math.exp(3.5 * (0.06 - 0.05))
    assert down == pytest.approx(24.85, abs=5e-3)
    assert times["A4", "F3", "walk"] == pytest.approx(down + 6 * math.exp(3.5 * 0.01))
