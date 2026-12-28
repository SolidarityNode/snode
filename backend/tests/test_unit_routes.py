"""Nearest facility and quickest route of each unit of a run (#254)."""

from __future__ import annotations

import pytest

from tests.conftest import CLOSE_E02, import_version, travel_times_run


def test_routes_take_the_run_minutes_with_and_without_the_scenario(
    as_admin, as_analyst, worker
) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    sid = as_analyst.post("/scenarios", json=CLOSE_E02).json()["id"]
    run = travel_times_run(as_analyst, {"scenario_id": sid})
    assert (
        as_analyst.get(
            f"/runs/{run['id']}/routes", params={"service": "S-HC", "mode": "walk"}
        ).status_code
        == 409
    )  # no results yet
    worker.run_until_idle()
    for mode in ("walk", "car"):
        got = as_analyst.get(f"/runs/{run['id']}/routes", params={"service": "S-HC", "mode": mode})
        assert got.status_code == 200
        body = got.json()
        assert (body["service_id"], body["mode"]) == ("S-HC", mode)
        rows = as_analyst.get(
            f"/runs/{run['id']}/results",
            params={"group": "G-OLD", "service": "S-HC", "indicator": f"travel_time_{mode}_min"},
        ).json()
        results = {r["unit_id"]: r for r in rows}
        assert {u["unit_id"] for u in body["units"]} == set(results)
        for u in body["units"]:
            # The minutes of the route equal the run's times (hand-check, DP-002).
            assert u["baseline"]["travel_time_min"] == results[u["unit_id"]]["baseline"]
            assert u["scenario"]["travel_time_min"] == results[u["unit_id"]]["median"]
    walk = as_analyst.get(
        f"/runs/{run['id']}/routes", params={"service": "S-HC", "mode": "walk"}
    ).json()
    a3 = next(u for u in walk["units"] if u["unit_id"] == "A3")
    assert (a3["baseline"]["facility_id"], a3["baseline"]["travel_time_min"]) == (
        "F1",
        pytest.approx(30.280, abs=1e-3),
    )
    assert a3["baseline"]["facility_name"]
    assert "E02" in a3["baseline"]["edge_ids"]
    assert a3["scenario"]["travel_time_min"] == pytest.approx(66.547, abs=1e-3)
    assert "E02" not in a3["scenario"]["edge_ids"]


def test_unknown_service_is_404(as_admin, as_analyst, worker) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    baseline = as_admin.get("/runs", params={"baseline": True}).json()[0]
    got = as_analyst.get(
        f"/runs/{baseline['id']}/routes", params={"service": "S-X", "mode": "walk"}
    )
    assert got.status_code == 404
    assert "S-X" in got.json()["detail"]
