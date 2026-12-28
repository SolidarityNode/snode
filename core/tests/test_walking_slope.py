"""Slope in walking times (Spec 01 R13; OQ-36; #93), with answers worked out by hand.

``k(S) = exp(3.5·(|S + 0.05| − 0.05))`` (Tobler 1993), on the minutes of flat ground:

* 6 min at 10 %: up exp(3.5 · 0.10) = 1.41907 → 8.51; down exp(3.5 · (0.05 − 0.05)) = 1 → 6.00;
  mean 7.26.
* E04 of the demo, 6 min at 2 % (80 m to 90 m over 500 m): up exp(0.07) = 1.07251 → 6.44; down
  exp(3.5 · (0.03 − 0.05)) = 0.93239 → 5.59; mean 6.01.
* E10 of the demo, 10.8 min at 40 m over 900 m (4.444 %): up exp(0.15554) = 1.16829 → 12.62; down
  exp(3.5 · (0.00556 − 0.05)) = 0.85596 → 9.24; mean 10.93.
* E14 of the demo, steps of 6 min at 8 % from F2 up to A6: up exp(0.28) = 1.32313 → 7.94; down
  exp(3.5 · (0.03 − 0.05)) = 0.93239 → 5.59.
"""

from __future__ import annotations

import csv
import dataclasses
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from solidaritynode_core.accessibility import (
    directed_graph,
    mean_both_ways,
    slope_factor,
    slope_may_count_twice,
    travel_time_buffer,
    travel_times,
    walking_slope_record,
)
from solidaritynode_core.model import (
    ModelResult,
    NetworkDisruption,
    NewEdge,
    Rationing,
    Scenario,
    ScenarioId,
    ScenarioKind,
    StudyArea,
    TransportMode,
)
from solidaritynode_core.model.study_area import NetworkEdge
from solidaritynode_core.scenarios import apply_overlay
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from solidaritynode_core.validation import run_diagnostic
from tests.fixtures import packages
from tests.test_paper1_model import _central

pytestmark = pytest.mark.skipif(not packages.PACKAGES.exists(), reason="packages not built")
WALK, CAR = TransportMode.WALK, TransportMode.CAR
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def area() -> StudyArea:
    """Demo package 1.0.0 with every parameter at its central value."""
    loaded = packages.load("1.0.0")
    assert loaded.paper1 is not None
    rows = tuple(_central(r) for r in loaded.paper1.parameter_rows)
    return dataclasses.replace(
        loaded, paper1=dataclasses.replace(loaded.paper1, parameter_rows=rows)
    )


def _edges(area: StudyArea, change: Callable[[NetworkEdge], NetworkEdge]) -> StudyArea:
    return dataclasses.replace(area, edges=tuple(change(e) for e in area.edges))


def _paper1(area: StudyArea, scenario: Scenario | None = None) -> ModelResult:
    return run_paper1_service_gap(area, scenario, {"n_samples": 3}, 1, lambda _: None)


def _nearest(result: ModelResult, unit: str, service: str) -> dict[str, object]:
    return next(
        r
        for r in result.tables["nearest_facility"]
        if (r["unit_id"], r["service_id"], r["mode"]) == (unit, service, "walk")
    )


# --- The factor and the mean of both ways --------------------------------------------------------


@pytest.mark.parametrize(
    ("minutes", "slope_pct", "up", "down", "mean"),
    [(6, 10, 8.51, 6.00, 7.26), (6, 2, 6.44, 5.59, 6.01), (10.8, 4.444, 12.62, 9.24, 10.93)],
)
def test_known_answers_up_down_and_mean(
    minutes: float, slope_pct: float, up: float, down: float, mean: float
) -> None:
    edge = NetworkEdge("E", "low", "high", {WALK: minutes, CAR: 1}, slope_pct=slope_pct)
    walk = directed_graph([edge], WALK)
    there, back = walk["low"]["high"]["weight"], walk["high"]["low"]["weight"]
    assert (there, back) == (pytest.approx(up, abs=5e-3), pytest.approx(down, abs=5e-3))
    assert float(mean_both_ways(there, back)) == pytest.approx(mean, abs=5e-3)
    car = directed_graph([edge], CAR)  # the slope does not change car times
    assert car["low"]["high"]["weight"] == car["high"]["low"]["weight"] == 1


def test_the_demo_edges_give_the_known_answers(area: StudyArea) -> None:
    edges = {e.id: e for e in area.edges}
    walk = directed_graph([edges["E04"], edges["E10"]], WALK)
    assert walk["N-F4"]["N-B1"]["weight"] == pytest.approx(6.44, abs=5e-3)
    assert walk["N-B1"]["N-F4"]["weight"] == pytest.approx(5.59, abs=5e-3)
    assert walk["N-F2"]["N-A6"]["weight"] == pytest.approx(12.62, abs=5e-3)
    assert walk["N-A6"]["N-F2"]["weight"] == pytest.approx(9.24, abs=5e-3)


def test_the_factor_is_one_on_flat_ground_and_least_at_minus_five_percent() -> None:
    assert slope_factor(0.0) == 1.0
    assert slope_factor(-0.10) == pytest.approx(1.0)
    assert slope_factor(-0.05) == pytest.approx(math.exp(-0.175))
    assert slope_factor(-0.20) == pytest.approx(math.exp(0.35))  # a steep descent is slow
    with pytest.raises(ValueError, match="finite"):
        slope_factor(math.nan)
    with pytest.raises(ValueError, match="slope must be a finite number"):
        NetworkEdge("E", "a", "b", {WALK: 1}, slope_pct=math.inf)


def test_the_mean_needs_both_ways() -> None:
    np.testing.assert_array_equal(
        mean_both_ways([10.0, 10.0, np.inf], [20.0, np.inf, 5.0]), [15.0, np.inf, np.inf]
    )


def test_the_slope_can_change_the_quickest_route() -> None:
    """The direct road climbs 20 % (10 min flat, 20.1 up); the way round is flat, 15 min."""
    edges = [
        NetworkEdge("direct", "U", "F", {WALK: 10}, slope_pct=20),
        NetworkEdge("round-1", "U", "M", {WALK: 7}),
        NetworkEdge("round-2", "M", "F", {WALK: 8}),
    ]
    graph = directed_graph(edges, WALK)
    up = travel_times(graph, {"u": "U"}, {"f": "F"}, "to_facility")
    down = travel_times(graph, {"u": "U"}, {"f": "F"}, "from_facility")
    assert up["u", "f"] == 15
    assert down["u", "f"] == pytest.approx(10 * math.exp(0.35))  # 14.19: 20 % downhill


# --- The Paper 1 model ---------------------------------------------------------------------------


def test_without_slope_the_results_are_those_of_before(area: StudyArea) -> None:
    """The table was written before the model used the slope, and is unchanged since (#93)."""
    flat = _paper1(_edges(area, lambda e: dataclasses.replace(e, slope_pct=None)))
    got = {(str(c.unit), str(c.group), str(c.service), c.indicator): c.value for c in flat.cells}
    with (FIXTURES / "paper1_known_answers_flat.csv").open(encoding="utf-8", newline="") as fh:
        expected = {
            (r["unit_id"], r["group_id"], r["service_id"], r["indicator"]): float(r["value"])
            for r in csv.DictReader(fh)
        }
    assert got.keys() == expected.keys()
    for key, value in expected.items():
        assert got[key] == pytest.approx(value, abs=1e-6), key
    assert flat.diagnostics["walking_slope"] == {
        "function": "tobler1993",
        "walking_edges": 19,
        "without_slope": 19,
    }


def test_the_run_records_the_function_and_the_edges_without_slope(area: StudyArea) -> None:
    some = _edges(area, lambda e: dataclasses.replace(e, slope_pct=None) if e.id == "E04" else e)
    expected = {"function": "tobler1993", "walking_edges": 19, "without_slope": 1}
    assert _paper1(some).diagnostics["walking_slope"] == expected
    diagnostic = run_diagnostic(some, None, {"n_samples": 5}, 1, lambda _: None)
    assert diagnostic.diagnostics["walking_slope"] == expected
    car_only = NetworkEdge("C", "a", "b", {CAR: 1})
    assert walking_slope_record([car_only])["walking_edges"] == 0


def test_the_details_keep_both_directions(area: StudyArea) -> None:
    """A6 walks down the steps E14 to F2 and climbs them back: 5.59 and 7.94 min (8 %)."""
    row = _nearest(_paper1(area), "A6", "S-SD")
    assert row["facility_id"] == "F2"
    assert row["outward_min"] == pytest.approx(6 * math.exp(3.5 * (0.03 - 0.05)))
    assert row["return_min"] == pytest.approx(6 * math.exp(3.5 * 0.08))


def test_residents_and_walking_staff_take_the_mean_of_both_ways(area: StudyArea) -> None:
    """Turning every slope round swaps the two directions, so the mean and the results stay.

    Without cars, so that the staff of home care walk too. A model that took one direction only
    would give other results.
    """

    def on_foot(e: NetworkEdge) -> NetworkEdge:
        return dataclasses.replace(e, travel_time_min={WALK: e.travel_time_min[WALK]})

    walking = _edges(area, on_foot)
    turned = _edges(walking, lambda e: dataclasses.replace(e, slope_pct=-(e.slope_pct or 0)))
    a, b = _paper1(walking), _paper1(turned)
    for x, y in zip(a.cells, b.cells, strict=True):
        assert x.value == pytest.approx(y.value), (x.unit, x.group, x.service, x.indicator)
    staff = {
        c.unit: c.value for c in a.cells if (c.group, c.indicator) == ("ALL", "accessibility_staff")
    }
    assert staff["A6"] is not None
    assert _nearest(a, "A6", "S-SD")["outward_min"] == pytest.approx(
        _nearest(b, "A6", "S-SD")["return_min"]
    )


def _closed_uphill(area: StudyArea, *edges: str) -> ModelResult:
    """The run with ``edges``, drawn from F2 up to A6, closed on foot in that direction only."""
    scenario = Scenario(
        id=ScenarioId("s"),
        name="s",
        kind=ScenarioKind.DISRUPTION,
        network_disruption=NetworkDisruption(
            frozenset({WALK}), frozenset(edges), directions=dict.fromkeys(edges, "inDirection")
        ),
        rationing=Rationing.UNIFORM,
    )
    return _paper1(_edges(area, lambda e: dataclasses.replace(e, closable=True)), scenario)


def _walking_coverage(result: ModelResult, unit: str) -> float:
    value = next(
        c.value
        for c in result.cells
        if (c.unit, c.group, c.service, c.indicator) == (unit, "ALL", "S-SD", "accessibility_walk")
    )
    assert value is not None
    return value


def test_a_road_closed_one_way_sends_only_that_way_round(area: StudyArea) -> None:
    """With the steps E14 closed uphill only, A6 still walks down them to F2 (5.59 min) and
    comes back by the road E10 (12.62 min). The mean, 9.11 min, is well within ``T₀``: access
    on foot stays, lower than with the steps open both ways (mean 6.77 min)."""
    result = _closed_uphill(area, "E14")
    row = _nearest(result, "A6", "S-SD")
    assert (row["facility_id"], row["beyond_share"]) == ("F2", 0.0)
    assert row["outward_min"] == pytest.approx(5.59, abs=5e-3)
    assert row["return_min"] == pytest.approx(12.62, abs=5e-3)
    assert 0 < _walking_coverage(result, "A6") < _walking_coverage(_paper1(area), "A6")


def test_no_access_on_foot_without_a_way_back(area: StudyArea) -> None:
    """Closing the steps E14 and the road E10 one way leaves A6 no way back from F2 on foot by
    them; the way round, past F1, is beyond ``T₀``, so nothing is covered on foot at A6."""
    result = _closed_uphill(area, "E10", "E14")
    row = _nearest(result, "A6", "S-SD")
    assert (row["facility_id"], row["beyond_share"]) == ("F2", 1.0)
    assert float(str(row["outward_min"])) < 6 < 60 < float(str(row["return_min"]))
    assert _walking_coverage(result, "A6") == 0


# --- Scenarios, the buffer and the check of the data ---------------------------------------------


def _new_road(area: StudyArea) -> NetworkEdge:
    """A walking road from A2 (55 m) up to A5 (110 m), 2 km in a straight line, 24 min flat."""
    scenario = Scenario(
        id=ScenarioId("s"),
        name="s",
        kind=ScenarioKind.COUNTERFACTUAL,
        interventions=(NewEdge("E-NEW", "N-A2", "N-A5", {WALK: 24.0}),),
    )
    return next(e for e in apply_overlay(area, scenario).area.edges if e.id == "E-NEW")


def test_a_new_road_takes_its_slope_from_its_two_nodes(area: StudyArea) -> None:
    road = _new_road(area)
    assert road.slope_pct == pytest.approx(100 * 55 / 2000)  # 2.75 %
    walk = directed_graph([road], WALK)
    assert walk["N-A2"]["N-A5"]["weight"] == pytest.approx(24 * math.exp(3.5 * 0.0275))
    assert walk["N-A5"]["N-A2"]["weight"] == pytest.approx(24 * math.exp(3.5 * (0.0225 - 0.05)))


def test_a_new_road_is_flat_when_an_elevation_is_unknown(area: StudyArea) -> None:
    known = {n: h for n, h in area.node_elevations.items() if n != "N-A5"}
    road = _new_road(dataclasses.replace(area, node_elevations=known))
    assert road.slope_pct is None
    assert directed_graph([road], WALK)["N-A2"]["N-A5"]["weight"] == 24
    same_place = dict.fromkeys(area.node_positions, (0.0, 0.0))
    assert _new_road(dataclasses.replace(area, node_positions=same_place)).slope_pct is None


def test_the_buffer_uses_the_slope() -> None:
    """10 min flat at 30 % is 28.6 min up and 24.0 down: beyond 20 min both ways."""
    steep = NetworkEdge("E", "U", "F", {WALK: 10}, slope_pct=30)
    flat = dataclasses.replace(steep, slope_pct=None)
    for edge, kept in ((steep, frozenset()), (flat, frozenset({"f"}))):
        found = travel_time_buffer([edge], {"u": "U"}, {"u": "U"}, {"f": "F"}, 20)
        assert found.facilities == kept


@pytest.mark.parametrize(
    ("slope", "there", "back", "expected"),
    [
        (2.0, 9.0, 6.0, True),
        (2.0, 6.0, 6.0, False),
        (0.0, 9.0, 6.0, False),
        (None, 9.0, 6.0, False),
        (2.0, 9.0, None, False),  # one way only, or one time for both ways
    ],
)
def test_a_slope_that_may_count_twice(
    slope: float | None, there: float, back: float | None, expected: bool
) -> None:
    assert slope_may_count_twice(slope, there, back) is expected
