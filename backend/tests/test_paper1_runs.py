"""Runs of the Paper 1 model (#72; Spec 01 R32, §8.2, §8.3; ADR 0017, ADR 0021).

Import → two baseline runs (Paper 1 and diagnostic) → results stored; the run records the
parameter-set version, its SHA-256 and ``P1W``; a scenario with changes keeps the diagnostic
model and is compared with the diagnostic baseline; runs of different models are not compared.
"""

from __future__ import annotations

import io
import json
import zipfile

from solidaritynode_backend.services.parameter_set import parameter_set_sha256
from tests.conftest import CLOSE_E02, import_version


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
    assert (main["status"], main["model_version"]) == ("succeeded", "0.1.0")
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
    }
    rows = as_analyst.get(
        f"/runs/{main['id']}/results",
        params={"group": "ALL", "service": "S-SD", "indicator": "service_gap"},
    ).json()
    assert {r["unit_id"] for r in rows} == {"A1", "A2", "A3", "A4", "A5", "A6"}  # core only
    a1 = next(r for r in rows if r["unit_id"] == "A1")
    assert a1["low"] <= a1["median"] <= a1["high"]
    assert a1["low"] < a1["high"]  # an interval from the draws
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
    assert len(meta["parameter_set"]["values"]) == 38
    assert {r["service_id"] for r in meta["parameter_set"]["services"]} == {"S-HC", "S-SD"}


def test_the_scenario_list_links_to_the_paper1_baseline(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    paper1 = _baselines(as_analyst)["paper1-service-gap"]
    baseline = next(s for s in as_analyst.get("/scenarios").json() if s["is_baseline"])
    assert baseline["latest_run"]["id"] == paper1["id"]
