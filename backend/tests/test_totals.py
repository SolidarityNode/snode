"""Municipality totals computed draw by draw (#82; Spec 01 §4.5; ADR 0017).

The worker adds the draws of the core units sample by sample for every additive indicator,
per group and service, and stores the totals with the run; ``GET /runs/{id}/totals`` reads them.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pytest
from sqlalchemy import text

from solidaritynode_backend.services.retention import expire_samples
from solidaritynode_backend.services.samples import read_samples
from tests.conftest import import_version

ADDITIVE = {"estimated_demand", "supply", "service_gap", "service_gap_car", "service_gap_no_car"}
CORE = {"A1", "A2", "A3", "A4", "A5", "A6"}


def _baselines(client: Any) -> dict[str, dict[str, Any]]:
    runs = client.get("/runs", params={"baseline": True}).json()
    return {r["model_id"]: r for r in runs}


def _samples_path(engine: Any, run_id: str) -> str:
    with engine.connect() as conn:
        query = text("SELECT samples_path FROM runs WHERE id = :id")
        path: str = conn.scalar(query, {"id": run_id})
    return path


def _paper1(as_admin: Any, as_analyst: Any, worker: Any) -> dict[str, Any]:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    return _baselines(as_analyst)["paper1-service-gap"]


def test_totals_are_the_draw_by_draw_sum_over_core_units(
    as_admin: Any,
    as_analyst: Any,
    worker: Any,
    engine: Any,
) -> None:
    run = _paper1(as_admin, as_analyst, worker)
    additive = {i["id"] for i in run["indicators"] if i["additive"]}
    assert additive == ADDITIVE
    totals = as_analyst.get(f"/runs/{run['id']}/totals").json()
    assert {t["indicator"] for t in totals} == ADDITIVE  # no share, no coverage
    keys = [(t["indicator"], t["group_id"], t["service_id"]) for t in totals]
    assert len(keys) == len(set(keys))  # one total per indicator, group and service
    assert {t["group_id"] for t in totals} >= {"ALL"}  # all residents is its own total

    # Known answer from the run's own draws: draw i of the total is the sum of draw i of A1..A6.
    frame = read_samples(_samples_path(engine, run["id"]), run["samples_sha256"], run["id"])
    draws = frame.to_pandas()
    gap_cell = (draws.indicator == "service_gap") & (draws.group_id == "ALL")
    cell = draws[gap_cell & (draws.service_id == "S-SD")]
    assert set(cell.unit_id.astype(str)) == CORE
    by_draw = cell.groupby("sample", observed=True)["value"].sum().to_numpy(dtype=np.float64)
    gap = as_analyst.get(
        f"/runs/{run['id']}/totals",
        params={"indicator": "service_gap", "group": "ALL", "service": "S-SD"},
    ).json()
    assert len(gap) == 1
    total = gap[0]
    assert (total["units"], total["missing_units"]) == (6, [])
    assert total["n_samples"] == len(by_draw)
    assert total["median"] == pytest.approx(float(np.median(by_draw)), rel=1e-6)
    assert total["low"] == pytest.approx(float(np.quantile(by_draw, 0.05)), rel=1e-6)
    assert total["high"] == pytest.approx(float(np.quantile(by_draw, 0.95)), rel=1e-6)

    # UAT: the interval is not the sum of the units' intervals.
    units = as_analyst.get(
        f"/runs/{run['id']}/results",
        params={"indicator": "service_gap", "group": "ALL", "service": "S-SD"},
    ).json()
    assert {u["unit_id"] for u in units} == CORE
    summed = (sum(u["low"] for u in units), sum(u["high"] for u in units))
    assert total["low"] != pytest.approx(summed[0], rel=1e-3)
    assert total["high"] != pytest.approx(summed[1], rel=1e-3)


def test_totals_stay_after_the_samples_are_deleted(
    as_admin: Any,
    as_analyst: Any,
    worker: Any,
    settings: Any,
    engine: Any,
) -> None:
    run = _paper1(as_admin, as_analyst, worker)
    before = as_analyst.get(f"/runs/{run['id']}/totals").json()
    expire_samples(engine, settings, now=datetime.now(UTC) + timedelta(days=31))
    assert as_analyst.get(f"/runs/{run['id']}").json()["samples_state"] == "deleted"
    assert as_analyst.get(f"/runs/{run['id']}/totals").json() == before


def test_runs_without_totals(
    as_admin: Any,
    as_analyst: Any,
    as_viewer: Any,
    worker: Any,
    engine: Any,
) -> None:
    run = _paper1(as_admin, as_analyst, worker)
    # The diagnostic model has no additive indicator, so it has no total.
    diagnostic = _baselines(as_analyst)["diagnostic-v0"]
    assert as_analyst.get(f"/runs/{diagnostic['id']}/totals").json() == []
    # Viewers read totals like any other result.
    assert as_viewer.get(f"/runs/{run['id']}/totals").status_code == 200
    # A run stored before totals existed is told to start again.
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM run_tables WHERE run_id = :id AND table_name = :n"),
            {"id": run["id"], "n": "municipality_totals"},
        )
    response = as_analyst.get(f"/runs/{run['id']}/totals")
    assert response.status_code == 409
    assert "start it again" in response.json()["detail"]
