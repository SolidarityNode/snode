"""Scenario D, roads made slower (Spec 01 R28; OQ-44; #199). Demo data only (DP-001, DP-002)."""

from __future__ import annotations

import pytest

from solidaritynode_core.model import (
    ChangeMode,
    EdgeChange,
    EdgeQuantity,
    ModelResult,
    Scenario,
    ScenarioId,
    ScenarioKind,
    StudyArea,
    TransportMode,
)
from solidaritynode_core.scenarios import slower_roads
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from tests.fixtures import packages

pytestmark = pytest.mark.skipif(not packages.PACKAGES.exists(), reason="packages not built")
CAR, WALK = TransportMode.CAR, TransportMode.WALK


def _slower(edge: str, mode: TransportMode, percent: float) -> EdgeChange:
    return EdgeChange(edge, mode, EdgeQuantity.TRAVEL_TIME, ChangeMode.RELATIVE, percent)


def _scenario(*changes: EdgeChange) -> Scenario:
    return Scenario(ScenarioId("d"), "d", ScenarioKind.COUNTERFACTUAL, interventions=changes)


@pytest.fixture(scope="module")
def area() -> StudyArea:
    return packages.load("1.0.0")


def _run(area: StudyArea, scenario: Scenario | None) -> ModelResult:
    return run_paper1_service_gap(area, scenario, {"n_samples": 400}, 1, lambda _: None)


def test_the_change_is_one_sentence_per_mode_and_percent() -> None:
    lines, covered = slower_roads(
        _scenario(
            _slower("E02", CAR, 20),
            _slower("E01", CAR, 20),
            _slower("E05", WALK, 10),
            _slower("E07", CAR, -10),  # faster: described edge by edge, not as scenario D
        )
    )
    assert lines == [
        "if roads E01, E02 take 20% longer by car",
        "if roads E05 take 10% longer on foot",
    ]
    assert covered == {"E01", "E02", "E05"}


def test_known_answer_every_car_road_20_percent_slower(area: StudyArea) -> None:
    """With every car road +20 %, a car trip without parking takes exactly 1.2 times as long.

    The way back of the nearest facility has no parking (OQ-53), so where the nearest facility
    stays the same, its median minutes are 1.2 times the baseline's, draw by draw.
    """
    roads = [e.id for e in area.edges if CAR in e.travel_time_min]
    scenario = _scenario(*(_slower(e, CAR, 20) for e in roads))
    base, slower = _run(area, None), _run(area, scenario)

    def back(result: ModelResult) -> dict[tuple[str, str], tuple[str, float]]:
        return {
            (r["unit_id"], r["service_id"]): (r["facility_id"], r["return_min"])
            for r in result.tables["nearest_facility"]
            if r["mode"] == "car"
        }

    before, after = back(base), back(slower)
    same = [k for k in before if before[k][0] == after[k][0]]
    assert len(same) >= 10
    for key in same:
        assert after[key][1] == pytest.approx(1.2 * before[key][1])
    # A2 to the desk F1 in town: 1.32 → 1.58 min (synthetic numbers).
    assert after[("A2", "S-SD")][1] == pytest.approx(1.5790, abs=1e-3)
    # Walking does not change.
    walk = {
        (r["unit_id"], r["service_id"]): r["outward_min"]
        for r in base.tables["nearest_facility"]
        if r["mode"] == "walk"
    }
    assert walk == {
        (r["unit_id"], r["service_id"]): r["outward_min"]
        for r in slower.tables["nearest_facility"]
        if r["mode"] == "walk"
    }
    assert slower.diagnostics["scenario_changes"] == [
        f"if roads {', '.join(sorted(roads))} take 20% longer by car"
    ]
