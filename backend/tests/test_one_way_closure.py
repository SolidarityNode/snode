"""Scenarios that close an edge one way only (ADR 0024; #169)."""

from __future__ import annotations

import copy
from typing import Any

from tests.conftest import CLOSE_E02, import_version, travel_times_run


def _one_way(direction: str, edge: str = "E02") -> dict[str, Any]:
    scenario = copy.deepcopy(CLOSE_E02)
    scenario["name"] = f"Close {edge} one way"
    scenario["body"]["closed_edges"]["directions"] = {edge: direction}
    return scenario


def test_a_one_way_closure_is_valid_and_old_scenarios_keep_their_meaning(
    as_admin: Any, as_analyst: Any
) -> None:
    import_version(as_admin, "1.0.0")
    assert as_analyst.post("/scenarios/validate", json=_one_way("inDirection")).json() == {
        "valid": True,
        "errors": [],
        "problems": [],
    }
    saved = as_analyst.post("/scenarios", json=CLOSE_E02).json()
    version = as_analyst.get(f"/scenarios/{saved['id']}/versions/1").json()
    assert version["body"]["closed_edges"].get("directions", {}) == {}  # closed both ways


def test_a_direction_for_an_edge_that_is_not_closed_is_refused(as_analyst: Any) -> None:
    bad = _one_way("inDirection", edge="E05")
    bad["body"]["closed_edges"]["directions"] = {"E05": "inDirection"}
    response = as_analyst.post("/scenarios/validate", json=bad).json()
    assert response["valid"] is False
    assert "direction given for edges that are not closed: E05" in str(response["errors"])
    sideways = _one_way("sideways")
    assert as_analyst.post("/scenarios/validate", json=sideways).json()["valid"] is False


def test_a_run_closes_one_way_and_says_which(as_admin: Any, as_analyst: Any, worker: Any) -> None:
    import_version(as_admin, "1.0.0")
    worker.run_until_idle()
    sid = as_analyst.post("/scenarios", json=_one_way("inDirection")).json()["id"]
    run = travel_times_run(as_analyst, {"scenario_id": sid, "seed": 7})
    assert worker.run_until_idle() == 2  # the Paper 1 run and its companion (#78)
    done = as_analyst.get(f"/runs/{run['id']}").json()
    assert done["status"] == "succeeded"
    assert done["model_version"] == "0.4.0"
    assert done["diagnostics"]["closed_directions"] == {"E02": "inDirection"}
    assert done["diagnostics"]["hand_check"]["scenario"]["checked"] == 0
    changes = as_analyst.get(f"/runs/{run['id']}/tables/unit_changes").json()
    a2 = next(r for r in changes if r["unit_id"] == "A2")
    assert "edge E02 closed from N-A2 to N-A3" in a2["details"]
