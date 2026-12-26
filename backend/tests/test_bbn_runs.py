"""The Paper 1 BBN in a run (#89; Spec 01 §4.4, R26; OQ-50; ADR 0004, ADR 0005).

The baseline run of demo package 1.0.0 learns one network per lens and service, stores its CPTs
and the explanations per core unit, writes the per-draw node values next to the samples and
exports the CPTs for expert checking.
"""

from __future__ import annotations

import io
import zipfile
from typing import Any

import pytest
from sqlalchemy import text

from solidaritynode_backend.services.samples import read_samples
from tests.conftest import import_version


def _paper1(as_admin: Any, as_analyst: Any, worker: Any) -> dict[str, Any]:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    runs = as_analyst.get("/runs", params={"baseline": True}).json()
    run: dict[str, Any] = next(r for r in runs if r["model_id"] == "paper1-service-gap")
    return run


def test_a4_high_gap_is_explained_with_probabilities(
    as_admin: Any, as_analyst: Any, worker: Any
) -> None:
    run = _paper1(as_admin, as_analyst, worker)
    rows = as_analyst.get(f"/runs/{run['id']}/tables/bbn_explanations").json()
    a4 = [
        r
        for r in rows
        if (r["unit_id"], r["group_id"], r["service_id"], r["gap_state"])
        == ("A4", "ALL", "S-SD", "High")
    ]
    top = [r for r in a4 if r["most_likely"]]
    assert len(top) == 1
    cause = top[0]
    # A4 has no facility of its own: on the demo, access without a car is the cause.
    assert (cause["cause"], cause["cause_state"]) == ("access_no_car", "low")
    assert cause["unit"] == pytest.approx(1.0)
    assert 0 < cause["network"] < 1  # the network's answer over all core units
    assert 0 < cause["gap_state_share"] <= 1
    diagnostics = as_analyst.get(f"/runs/{run['id']}").json()["diagnostics"]["bbn"]
    assert diagnostics["gap_thresholds"] == [0.1, 0.3]
    assert len(diagnostics["networks"]) == 8  # 4 lenses x 2 services


def test_cpts_rows_sum_to_one_and_are_exported(as_admin: Any, as_analyst: Any, worker: Any) -> None:
    run = _paper1(as_admin, as_analyst, worker)
    cpts = as_analyst.get(f"/runs/{run['id']}/tables/bbn_cpts").json()
    totals: dict[tuple[str, str, str, str], float] = {}
    for r in cpts:
        key = (r["group_id"], r["service_id"], r["node"], r["parents"])
        totals[key] = totals.get(key, 0.0) + r["probability"]
    assert all(t == pytest.approx(1.0) for t in totals.values())
    assert {r["node"] for r in cpts} == {
        "demand",
        "access_no_car",
        "access_car",
        "capacity_in_reach",
        "service_gap_state",
    }
    export = as_analyst.get(f"/runs/{run['id']}/export")
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        assert any(name.endswith("bbn_cpts.csv") for name in archive.namelist())


def test_what_if_guide_is_stored_and_exported(as_admin: Any, as_analyst: Any, worker: Any) -> None:
    """OQ-61 (#322): the guide of the area, with its marks and what cannot be set."""
    run = _paper1(as_admin, as_analyst, worker)
    rows = as_analyst.get(f"/runs/{run['id']}/tables/bbn_what_if").json()
    assert len(rows) == 4 * 2 * 4 * 3 * 3  # lenses, services, causes, cause states, gap states
    assert set(rows[0]) == {
        "group_id",
        "service_id",
        "cause",
        "cause_state",
        "gap_state",
        "probability",
        "without",
        "never_drawn_share",
        "accurate",
        "cannot_set",
    }  # probabilities only: no value in service units
    high = {
        r["cause_state"]: r
        for r in rows
        if (r["group_id"], r["service_id"], r["cause"], r["gap_state"])
        == ("ALL", "S-SD", "capacity_in_reach", "High")
    }
    assert high["high"]["probability"] < high["high"]["without"] < high["low"]["probability"]
    assert {(r["service_id"], r["cause"]) for r in rows if r["cannot_set"]} == {
        ("S-HC", "access_car")
    }
    assert any(not r["accurate"] for r in rows)
    diagnostics = as_analyst.get(f"/runs/{run['id']}").json()["diagnostics"]["bbn"]
    assert diagnostics["what_if"]["never_drawn_limit"] == 0.05
    export = as_analyst.get(f"/runs/{run['id']}/export")
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        assert any(name.endswith("bbn_what_if.csv") for name in archive.namelist())


def test_node_values_are_stored_per_draw(
    as_admin: Any, as_analyst: Any, worker: Any, engine: Any
) -> None:
    """R26: the per-draw values of the BBN nodes are next to the samples."""
    run = _paper1(as_admin, as_analyst, worker)
    with engine.connect() as conn:
        path = conn.scalar(text("SELECT samples_path FROM runs WHERE id = :id"), {"id": run["id"]})
    frame = read_samples(path, run["samples_sha256"], run["id"]).to_pandas()
    stored = set(frame.indicator.astype(str))
    assert {
        "bbn_access_no_car",
        "bbn_access_car",
        "bbn_capacity_in_reach",
        "bbn_gap_state",
    } <= stored
    states = frame[frame.indicator == "bbn_gap_state"]["value"].dropna()
    assert set(states.unique()) <= {0.0, 1.0, 2.0}
