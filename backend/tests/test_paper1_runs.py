"""Runs of the Paper 1 model (#72; Spec 01 R32, §8.2, §8.3; ADR 0017, ADR 0021).

Import → two baseline runs (Paper 1 and diagnostic) → results stored; the run records the
parameter-set version, its SHA-256 and ``P1W``; a scenario with changes keeps the diagnostic
model and is compared with the diagnostic baseline; runs of different models are not compared.
"""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from solidaritynode_core.uncertainty import ParameterSetSampler
from solidaritynode_core.uncertainty.sampling import KEY_COLUMNS

from solidaritynode_backend.services.packages import read_package
from solidaritynode_backend.services.parameter_set import parameter_set_sha256
from solidaritynode_backend.services.retention import expire_samples
from solidaritynode_backend.services.samples import file_sha256
from tests.conftest import CLOSE_E02, PACKAGES, import_version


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
    assert (main["status"], main["model_version"]) == ("succeeded", "0.3.0")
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


def test_scenarios_with_changes_keep_the_diagnostic_model(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    run = as_analyst.post("/runs", json={"scenario_id": sid, "seed": 3}).json()
    assert run["model_id"] == "diagnostic-v0"
    assert run["parameter_set_version"] is None
    worker.run_until_idle()

    compared = as_analyst.get(f"/runs/{run['id']}/compare").json()
    assert compared["run_b"]["model_id"] == "diagnostic-v0"  # the baseline of the same model
    assert compared["run_b"]["is_baseline"] is True

    paper1 = _baselines(as_analyst)["paper1-service-gap"]
    refused = as_analyst.get(f"/runs/{run['id']}/compare", params={"with": paper1["id"]})
    assert refused.status_code == 409
    assert "different models" in refused.json()["detail"]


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
    assert len(meta["parameter_set"]["values"]) == 40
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
