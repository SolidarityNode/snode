"""Network changes of a scenario take effect (Spec 01 R28; ADR 0016; #79).

Known answers on demo package 1.0.0, from the package's hand-checked times (DP-002). A4 reaches
F1 only by E13 (A4–A5, 5 km, 60 min on foot, 10 min by car) and E08 (A5–F1, 18 and 3 min):
78 min on foot, 13 min by car.

* A new road from A4 to F1, 2.5 km (the straight line between the two nodes), at the demo's
  speeds (12 min/km on foot, 2 min/km by car): 30 and 5 min, so A4 reaches F1 in 30 and 5 min.
* E13 on foot −50 % travel time: 60 → 30 min, so 30 + 18 = 48 min.
* E13 by car +20 km/h: 5 km in 10 min is 30 km/h; 50 km/h gives 6 min, so 6 + 3 = 9 min.
* E13 by car +25 % speed: 10 / 1.25 = 8 min, so 11 min.
* Both directions change: E04 on foot is 9 min one way and 6 back (uphill); +50 % gives 13.5 and
  9. E11 by car is one-way (only back, 4 min); +100 % gives 8, and the closed way stays closed.
"""

from __future__ import annotations

import pytest

from solidaritynode_core.model import (
    ChangeMode,
    EdgeChange,
    EdgeQuantity,
    NetworkDisruption,
    NewEdge,
    Rationing,
    Scenario,
    ScenarioId,
    ScenarioKind,
    StudyArea,
    TransportMode,
)
from solidaritynode_core.scenarios import apply_overlay, check_references
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from solidaritynode_core.validation import run_diagnostic
from tests.fixtures import packages

pytestmark = pytest.mark.skipif(not packages.PACKAGES.exists(), reason="packages not built")
WALK, CAR = TransportMode.WALK, TransportMode.CAR
ROAD = NewEdge("E-A4-F1", "N-A4", "N-F1", {WALK: 30.0, CAR: 5.0})


def _scenario(*interventions: object, close: frozenset[str] = frozenset()) -> Scenario:
    return Scenario(
        id=ScenarioId("network"),
        name="network",
        kind=ScenarioKind.DISRUPTION if close else ScenarioKind.COUNTERFACTUAL,
        interventions=tuple(interventions),  # type: ignore[arg-type]
        network_disruption=NetworkDisruption(frozenset({WALK}), close) if close else None,
        rationing=Rationing.UNIFORM if close else None,
    )


@pytest.fixture(scope="module")
def area() -> StudyArea:
    return packages.load("1.0.0")


def _after(area: StudyArea, scenario: Scenario, unit: str, facility: str) -> dict[str, float]:
    result = run_diagnostic(area, scenario, {"n_samples": 5}, 1, lambda _: None)
    return {
        r["mode"]: r["after_min"]
        for r in result.tables["travel_times"]
        if (r["unit_id"], r["facility_id"]) == (unit, facility)
    }


def test_baseline_known_answer(area: StudyArea) -> None:
    assert _after(area, _scenario(), "A4", "F1") == {"walk": 78.0, "car": 13.0}


def test_a_new_road_shortens_the_trip(area: StudyArea) -> None:
    assert _after(area, _scenario(ROAD), "A4", "F1") == {"walk": 30.0, "car": 5.0}


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (EdgeChange("E13", WALK, EdgeQuantity.TRAVEL_TIME, ChangeMode.RELATIVE, -50), (48.0, 13)),
        (EdgeChange("E13", CAR, EdgeQuantity.SPEED, ChangeMode.ABSOLUTE, 20), (78.0, 9.0)),
        (EdgeChange("E13", CAR, EdgeQuantity.SPEED, ChangeMode.RELATIVE, 25), (78.0, 11.0)),
        (EdgeChange("E13", WALK, EdgeQuantity.TRAVEL_TIME, ChangeMode.ABSOLUTE, -30), (48.0, 13)),
    ],
)
def test_an_edge_change_changes_the_trip(
    area: StudyArea, change: EdgeChange, expected: tuple[float, float]
) -> None:
    after = _after(area, _scenario(change), "A4", "F1")
    assert (after["walk"], after["car"]) == pytest.approx(expected)


def test_both_directions_change_and_a_closed_way_stays_closed(area: StudyArea) -> None:
    uphill = EdgeChange("E04", WALK, EdgeQuantity.TRAVEL_TIME, ChangeMode.RELATIVE, 50)
    one_way = EdgeChange("E11", CAR, EdgeQuantity.TRAVEL_TIME, ChangeMode.RELATIVE, 100)
    overlay = apply_overlay(area, _scenario(uphill, one_way))
    edges = {e.id: e for e in overlay.area.edges}
    assert (edges["E04"].minutes(WALK), edges["E04"].minutes(WALK, forward=False)) == (13.5, 9.0)
    assert (edges["E11"].minutes(CAR), edges["E11"].minutes(CAR, forward=False)) == (None, 8.0)
    assert [r.detail for r in overlay.network] == [
        "edge E04 walk: 9 / 6 -> 13.5 / 9 min",
        "edge E11 car: 4 -> 8 min",
    ]
    baseline = {e.id: e for e in area.edges}
    assert edges["E04"].minutes(CAR) == baseline["E04"].minutes(CAR)  # other modes unchanged


def test_changes_are_reported_per_spatial_unit(area: StudyArea) -> None:
    result = run_diagnostic(area, _scenario(ROAD), {"n_samples": 5}, 1, lambda _: None)
    details = {r["unit_id"]: r["details"] for r in result.tables["unit_changes"]}
    line = "new edge E-A4-F1 N-A4-N-F1 (car 5 min, walk 30 min)"
    assert details["A4"] == [line]
    assert details["A2"] == [line]  # F1's node is in A2
    assert details["A1"] == []
    assert "recorded_only" not in result.diagnostics


def test_a_change_may_refer_to_a_new_edge_of_the_same_scenario(area: StudyArea) -> None:
    slower = EdgeChange("E-A4-F1", WALK, EdgeQuantity.TRAVEL_TIME, ChangeMode.ABSOLUTE, 10)
    assert _after(area, _scenario(slower, ROAD), "A4", "F1")["walk"] == 40.0


def test_a_new_road_that_is_also_closed_has_no_net_effect(area: StudyArea) -> None:
    scenario = _scenario(ROAD, close=frozenset({"E-A4-F1"}))
    assert _after(area, scenario, "A4", "F1")["walk"] == 78.0
    overlay = apply_overlay(area, scenario)
    assert overlay.network[-1].detail == (
        "new edge E-A4-F1 is closed by the same scenario: added, then closed, so no net effect "
        "(OQ-30)"
    )


def test_the_hand_check_skips_the_modes_whose_network_changed(area: StudyArea) -> None:
    walk_only = NewEdge("E-A4-F1", "N-A4", "N-F1", {WALK: 30.0})
    result = run_diagnostic(area, _scenario(walk_only), {"n_samples": 5}, 1, lambda _: None)
    check = result.diagnostics["hand_check"]["scenario"]
    assert check["by_mode"] == {"walk": 0, "car": 48}
    assert check["passed"] == check["checked"] == 48


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (
            EdgeChange("E-A4-F1", CAR, EdgeQuantity.SPEED, ChangeMode.ABSOLUTE, 10),
            "edge E-A4-F1: has no length in the data, so a speed in km/h cannot be applied",
        ),
        (
            EdgeChange("E13", CAR, EdgeQuantity.SPEED, ChangeMode.ABSOLUTE, -30),
            "edge E13: car speed would not stay positive; to close a road use closed edges",
        ),
        (
            EdgeChange("E14", CAR, EdgeQuantity.TRAVEL_TIME, ChangeMode.RELATIVE, 10),
            "edge E14: has no car travel time to change",
        ),
    ],
)
def test_changes_that_cannot_be_applied_are_reported(
    area: StudyArea, change: EdgeChange, problem: str
) -> None:
    problems = check_references(area, _scenario(ROAD, change))
    assert any(problem in p for p in problems), problems


def test_the_paper1_model_still_runs_the_baseline_only(area: StudyArea) -> None:
    """Scenarios with changes keep the diagnostic model until #78 (maintainer, 2026-12-14)."""
    with pytest.raises(ValueError, match="baseline only"):
        run_paper1_service_gap(area, _scenario(ROAD), {"n_samples": 5}, 1, lambda _: None)
