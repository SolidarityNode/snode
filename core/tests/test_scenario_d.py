"""Scenario D, roads made slower (Spec 01 R28; OQ-44; #199). Demo data only (DP-001, DP-002)."""

from __future__ import annotations

import numpy as np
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


TOWN = ("E01", "E02", "E03a", "E07", "E08a", "E09a", "E12")


def test_why_the_supply_changes_with_slower_town_roads(area: StudyArea) -> None:
    """OQ-60 on the demo (#313): town roads 20 % slower by car, home care, all residents.

    A1 gains supply although its own trips get longer: the trip costs it, and hours per person
    at the facilities rise because far-off units reach them less (synthetic numbers, 1,000
    draws: +0.9 = −0.7 + 1.6). The change equals the difference of the two runs' supply.
    """
    scenario = _scenario(*(_slower(e, CAR, 20) for e in TOWN))
    config = {"n_samples": 1000}
    base = run_paper1_service_gap(area, None, config, 1, lambda _: None)
    slower = run_paper1_service_gap(area, scenario, config, 1, lambda _: None)
    assert "change_causes" not in base.tables
    rows = {
        (r["unit_id"], r["group_id"], r["service_id"], r["car_access_class"]): r
        for r in slower.tables["change_causes"]
    }
    a1 = rows[("A1", "ALL", "S-HC", "total")]
    assert a1["change_median"] == pytest.approx(0.9, abs=0.1)
    assert a1["trip_median"] == pytest.approx(-0.7, abs=0.1)
    assert a1["hours_median"] == pytest.approx(1.6, abs=0.1)
    assert a1["capacity_median"] == pytest.approx(0.0, abs=1e-9)  # no capacity changed
    assert a1["change_low"] < a1["change_median"] < a1["change_high"]

    def supply(result: ModelResult) -> dict[tuple[str, str, str], np.ndarray]:
        return {
            (s.unit, s.group, s.service): s.values
            for s in result.samples
            if s.indicator == "supply"
        }

    before, after = supply(base), supply(slower)
    for (unit, group, service, klass), row in rows.items():
        if klass != "total":
            continue
        diff = after[(unit, group, service)] - before[(unit, group, service)]
        assert row["change_median"] == pytest.approx(float(np.median(diff)), abs=1e-6)
