"""Traffic and parking in car travel times (Spec 01 R11; OQ-53, OQ-54; #204).

Known answers: the hand-checked car times of the demo (#208, ``hand_check_car_zones.csv``),
including the route A5 -> F1 through two zones. Without a value, the model gives the same
results as without the parameters (factor 1, parking 0 minutes) and says so.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping

import numpy as np
import pytest

from solidaritynode_core.accessibility import (
    car_travel_times,
    nearest_facility_draws,
)
from solidaritynode_core.model import (
    FacilityId,
    ModelResult,
    NetworkEdge,
    StudyArea,
    TransportMode,
    UnitId,
)
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from solidaritynode_core.uncertainty import ParameterSetSampler
from tests.fixtures import demo, packages

CAR = TransportMode.CAR
ZONE_PARAMETERS = ("traffic_factor", "parking_min")


def _most_likely(area: StudyArea, parameter: str) -> dict[str | None, float]:
    assert area.paper1 is not None
    return {
        (r.get("zone_type") or None): float(r["most_likely"])
        for r in area.paper1.parameter_rows
        if r["parameter"] == parameter
    }


def _central(row: Mapping[str, str]) -> dict[str, str]:
    """A ``pert`` row as ``fixed`` at its most likely value; other rows as they are."""
    if row["family"] != "pert":
        return dict(row)
    return {**row, "family": "fixed", "value": row["most_likely"]}


def _with_rows(area: StudyArea, rows: list[dict[str, str]]) -> StudyArea:
    assert area.paper1 is not None
    return dataclasses.replace(
        area, paper1=dataclasses.replace(area.paper1, parameter_rows=tuple(rows))
    )


def _run(area: StudyArea, n: int = 30, seed: int = 5) -> ModelResult:
    return run_paper1_service_gap(area, None, {"n_samples": n}, seed, lambda _: None)


@pytest.fixture(scope="module")
def area() -> StudyArea:
    return packages.load("1.0.0")


def test_the_hand_checked_car_times_of_the_demo(area: StudyArea) -> None:
    """``hand_check_car_zones.csv`` (#208): traffic per edge before the shortest path, parking
    once at the destination's zone type (the facility, or the unit for a staff trip)."""
    assert area.paper1 is not None
    factor = _most_likely(area, "traffic_factor")
    parking = _most_likely(area, "parking_min")
    traffic = {z: np.array([k]) for z, k in factor.items()}
    # Every facility of the demo, also F4 (in package 1.1.0 only) and F3 (closed there).
    places = {f["facility_id"]: f for f in demo.read_layer("facilities")}
    rows = demo.read_csv("hand_check_car_zones.csv")
    assert rows
    for row in rows:
        unit, facility = UnitId(row["unit_id"]), FacilityId(row["facility_id"])
        found = car_travel_times(
            area.edges,
            {unit: area.unit_nodes[unit]},
            {facility: places[facility]["node_id"]},
            row["direction"],  # type: ignore[arg-type]
            traffic,
        )
        zone = (
            places[facility]["zone_type"]
            if row["direction"] == "to_facility"
            else area.paper1.unit_zone[unit]
        )
        assert zone == row["parking_zone_type"]
        assert float(found[0, 0, 0]) == pytest.approx(float(row["with_traffic_min"]))
        assert float(found[0, 0, 0]) + parking[zone] == pytest.approx(float(row["car_time_min"]))
    # The route through two zones: E08b 2 min x 1.1 + E08a 1 min x 1.3, + 5 min in town.
    a5 = next(r for r in rows if r["unit_id"] == "A5")
    assert float(a5["car_time_min"]) == pytest.approx(8.5)


def test_the_model_uses_the_same_car_times(area: StudyArea) -> None:
    """The nearest-facility table of a run at the most likely values repeats the hand check."""
    assert area.paper1 is not None
    central = _run(_with_rows(area, [_central(r) for r in area.paper1.parameter_rows]), n=3)
    nearest = {
        (r["unit_id"], r["service_id"], r["mode"]): r for r in central.tables["nearest_facility"]
    }
    # A5 to a desk by car: F1 in town takes 8.5 min (hand check), F2 on the slopes 8.38 min
    # (E05 4 min + E10 1.8 min, x 1.1, + 2 min parking), so F2 is the nearest; back without
    # parking 6.38 min. Without traffic and parking F1 (3 min) was nearer than F2 (5.8 min).
    a5 = nearest[("A5", "S-SD", "car")]
    assert (a5["facility_id"], a5["outward_min"]) == ("F2", pytest.approx(8.38))
    assert a5["return_min"] == pytest.approx(6.38)
    assert a5["nearest_share"] == 1.0
    a2 = nearest[("A2", "S-SD", "car")]  # in town: E07 1 min x 1.3 + 5 min parking
    assert (a2["facility_id"], a2["outward_min"]) == ("F1", pytest.approx(6.3))
    assert central.diagnostics["car_time_defaults"] == []


def test_without_values_the_results_equal_those_without_the_parameters(area: StudyArea) -> None:
    """OQ-53 point 4: no traffic or parking row gives factor 1 and 0 minutes, and the run
    names what had no value."""
    assert area.paper1 is not None
    without = [dict(r) for r in area.paper1.parameter_rows if r["parameter"] not in ZONE_PARAMETERS]
    neutral = without + [
        {**r, "family": "fixed", "low": "", "most_likely": "", "high": "", "value": v}
        for r in area.paper1.parameter_rows
        for p, v in (("traffic_factor", "1"), ("parking_min", "0"))
        if r["parameter"] == p
    ]
    missing = _run(_with_rows(area, without))
    explicit = _run(_with_rows(area, neutral))
    # Also the same as a package without zones at all (no zone type on any edge or place).
    bare = dataclasses.replace(
        _with_rows(area, without),
        edges=tuple(dataclasses.replace(e, zone_type=None) for e in area.edges),
    )
    assert bare.paper1 is not None
    bare = dataclasses.replace(
        bare, paper1=dataclasses.replace(bare.paper1, unit_zone={}, facility_zone={})
    )
    no_zones = _run(bare)
    for other in (explicit, no_zones):
        assert [(c.unit, c.group, c.service, c.indicator) for c in missing.cells] == [
            (c.unit, c.group, c.service, c.indicator) for c in other.cells
        ]
        for a, b in zip(missing.cells, other.cells, strict=True):
            assert a.value == pytest.approx(b.value, nan_ok=True), a
    defaults = missing.diagnostics["car_time_defaults"]
    assert {d["parameter"] for d in defaults} == set(ZONE_PARAMETERS)
    assert {d["zone_type"] for d in defaults if d["parameter"] == "traffic_factor"} == {
        "urban",
        "peri_urban",
        "rural",
    }
    assert no_zones.diagnostics["car_time_defaults"] == [
        {"parameter": "traffic_factor", "zone_type": None},
        {"parameter": "parking_min", "zone_type": None},
    ]
    assert explicit.diagnostics["car_time_defaults"] == []


def test_parking_raises_the_gap_where_a_car_trip_crosses_the_limit(area: StudyArea) -> None:
    """The UAT of #204: more parking minutes, a larger gap (car class), never a smaller one."""
    assert area.paper1 is not None
    rows = [_central(r) for r in area.paper1.parameter_rows]
    longer = [
        {**r, "value": str(float(r["value"]) + 20)} if r["parameter"] == "parking_min" else r
        for r in rows
    ]
    base, parked = _run(_with_rows(area, rows), n=3), _run(_with_rows(area, longer), n=3)

    def gaps(result: ModelResult) -> dict[tuple[str, str, str], float]:
        return {
            (str(c.unit), str(c.group), str(c.service)): float(c.value or 0.0)
            for c in result.cells
            if c.indicator == "service_gap_car"
        }

    # Capacity moves to whoever still reaches it, so a cell may also fall; in total the gap
    # of residents with a car rises, and it rises where a trip now crosses the car T₀.
    before, after = gaps(base), gaps(parked)
    assert sum(after.values()) > sum(before.values())
    assert after[("A1", "ALL", "S-SD")] > before[("A1", "ALL", "S-SD")]


def test_a_whole_area_row_scales_the_network_times(area: StudyArea) -> None:
    """Without a zone layer, one factor for every edge: the routes stay, the times scale."""
    plain = tuple(dataclasses.replace(e, zone_type=None) for e in area.edges)
    origins = {u: area.unit_nodes[u] for u in sorted(area.unit_nodes)}
    targets = {f: area.facility_nodes[f] for f in sorted(area.facility_nodes)}
    one = car_travel_times(plain, origins, targets, "to_facility", {None: np.array([1.0])})
    scaled = car_travel_times(plain, origins, targets, "to_facility", {None: np.array([1.0, 1.5])})
    assert np.allclose(scaled[..., 0], one[..., 0])
    finite = np.isfinite(one[..., 0])
    assert np.allclose(scaled[..., 1][finite], 1.5 * one[..., 0][finite])


def test_traffic_can_change_the_quickest_route() -> None:
    """Traffic is applied per edge before the shortest path (OQ-53 point 1)."""
    edges = (
        NetworkEdge("town", "U", "F", {CAR: 10}, zone_type="urban"),
        NetworkEdge("ring1", "U", "R", {CAR: 6}, zone_type="rural"),
        NetworkEdge("ring2", "R", "F", {CAR: 6}, zone_type="rural"),
    )
    traffic = {"urban": np.array([1.0, 1.5]), "rural": np.array([1.0, 1.0])}
    times = car_travel_times(edges, {"U": "U"}, {"F": "F"}, "to_facility", traffic)
    # Free roads: through the town in 10 min; heavy town traffic: 15 min, so the ring (12 min).
    assert times[0, 0].tolist() == [10.0, 12.0]


def test_zone_rows_apply_before_the_whole_area_row() -> None:
    """ADR 0021: a row for the zone type is more specific than the row for the whole area."""
    base = {
        "group_id": "",
        "service_id": "",
        "mode": "",
        "component": "",
        "area_id": "",
        "facility_id": "",
        "family": "fixed",
    }
    rows = [
        {**base, "parameter": "parking_min", "zone_type": "", "value": "2"},
        {**base, "parameter": "parking_min", "zone_type": "urban", "value": "6"},
    ]
    draws = ParameterSetSampler.from_csv(rows).sample(1, seed=1)
    assert draws.resolve("parking_min", zone="urban").tolist() == [6.0]
    assert draws.resolve("parking_min", zone="rural").tolist() == [2.0]
    assert draws.resolve("parking_min", zone=None).tolist() == [2.0]


def test_the_nearest_facility_is_the_one_nearest_in_most_draws() -> None:
    """Car times vary by draw: report the facility nearest most often, with its interval."""
    outward = {"F1": np.array([5.0, 9.0, 6.0, 7.0]), "F2": np.array([8.0, 8.0, 8.0, np.inf])}
    back = {"F1": np.array([4.0, 4.0, 4.0, 4.0]), "F2": np.array([7.0, 7.0, 7.0, 7.0])}
    best = nearest_facility_draws(outward, back)
    assert best is not None
    assert (best.facility, best.share) == ("F1", 0.75)
    median, low, high = best.outward_min
    assert median == pytest.approx(6.5)
    assert low < median < high
    assert best.return_min == (4.0, 4.0, 4.0)
    assert nearest_facility_draws({"F1": np.array([np.inf])}, {}) is None
