"""Why a scenario changes the supply: the symmetric rule of OQ-60 (Spec 01 §8.4; #313).

Known answer: KA-2 of Spec 01 §9 with U2's road 25 % slower on foot (30 → 37.5 min, so
``w = 0.25445``, KA-1), worked by hand below; a capacity change with the same weights; and a
property test on random synthetic inputs, with a new facility, that the parts add up to the
change in every draw.
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Sequence

import numpy as np
import pytest

from solidaritynode_core.accessibility import ServiceTravel, T0Key, WhoTravels, access_weights
from solidaritynode_core.capacity import (
    ALL_RESIDENTS,
    TwoStepAllocator,
    share_supply_change,
    split_by_car_access,
)
from solidaritynode_core.model import IndexedValues, TransportMode
from solidaritynode_core.model.notation import Dim

WALK, CAR = TransportMode.WALK, TransportMode.CAR
DEMAND = {"U1": {ALL_RESIDENTS: 100.0, "G": 20.0}, "U2": {ALL_RESIDENTS: 100.0, "G": 20.0}}


def _weights(walk: Sequence[float]) -> IndexedValues:
    times = IndexedValues(
        np.array([[[w, math.inf]] for w in walk]),
        {Dim.UNIT: ["U1", "U2"], Dim.FACILITY: ["F"], Dim.MODE: ["walk", "car"]},
        name="t",
    )
    return access_weights(
        times,
        groups=[ALL_RESIDENTS, "G"],
        services={"S": ServiceTravel(WhoTravels.RESIDENTS, 30)},
        t0={T0Key(WALK): 45.0, T0Key(CAR): 20.0},
        t0_staff={},
    )


def _demand() -> IndexedValues:
    values = np.array([[[DEMAND[u][g]] for g in (ALL_RESIDENTS, "G")] for u in ("U1", "U2")])
    demand = IndexedValues(
        values,
        {Dim.UNIT: ["U1", "U2"], Dim.GROUP: [ALL_RESIDENTS, "G"], Dim.SERVICE: ["S"]},
        name="estimated_demand",
    )
    shares = IndexedValues([0.0, 0.0], {Dim.GROUP: [ALL_RESIDENTS, "G"]}, name="share")
    return split_by_car_access(demand, shares)


def _capacity(value: float) -> IndexedValues:
    return IndexedValues([[value]], {Dim.FACILITY: ["F"], Dim.SERVICE: ["S"]}, name="c")


def _at(values: IndexedValues, unit: str, group: str = ALL_RESIDENTS) -> float:
    labels: dict[str, Hashable] = {"unit": unit, "group": group, "class": "no_car", "service": "S"}
    return float(values.sel(**labels).to_numpy())


def test_ka2_slower_road_is_shared_between_the_trip_and_hours_per_person() -> None:
    """By hand: R = 100 / 149.358 = 0.669532 before, 100 / 125.445 = 0.797162 after.

    U1 (0 min, w = 1 both times): change 100 × (0.797162 − 0.669532) = +12.763, all hours per
    person, through competition (fewer people from U2 now reach F).
    U2: trip 100 × (0.25445 − 0.49358) × (0.669532 + 0.797162)/2 = −17.537;
    hours 100 × (0.797162 − 0.669532) × (0.49358 + 0.25445)/2 = +4.774; change −12.763.
    """
    causes = share_supply_change(
        _demand(), _capacity(100.0), _weights([0, 30]), _capacity(100.0), _weights([0, 37.5])
    )
    assert _at(causes.change, "U1") == pytest.approx(12.763, abs=1e-3)
    assert _at(causes.trip, "U1") == pytest.approx(0.0, abs=1e-9)
    assert _at(causes.hours, "U1") == pytest.approx(12.763, abs=1e-3)
    assert _at(causes.competition, "U1") == pytest.approx(12.763, abs=1e-3)
    assert _at(causes.capacity, "U1") == pytest.approx(0.0, abs=1e-9)
    assert _at(causes.change, "U2") == pytest.approx(-12.763, abs=1e-3)
    assert _at(causes.trip, "U2") == pytest.approx(-17.537, abs=1e-3)
    assert _at(causes.hours, "U2") == pytest.approx(4.774, abs=1e-3)
    # The group has a fifth of the demand, so a fifth of each part.
    assert _at(causes.trip, "U2", "G") == pytest.approx(-17.537 / 5, abs=1e-3)


def test_a_capacity_change_is_all_capacity() -> None:
    """KA-2 with capacity 150 instead of 100 and the same weights: U1 gains 33.477, all capacity."""
    causes = share_supply_change(
        _demand(), _capacity(100.0), _weights([0, 30]), _capacity(150.0), _weights([0, 30])
    )
    assert _at(causes.change, "U1") == pytest.approx(33.477, abs=1e-3)
    assert _at(causes.capacity, "U1") == pytest.approx(33.477, abs=1e-3)
    assert _at(causes.trip, "U1") == pytest.approx(0.0, abs=1e-9)
    assert _at(causes.competition, "U1") == pytest.approx(0.0, abs=1e-9)


def test_the_parts_add_up_to_the_change_in_every_draw() -> None:
    """Random inputs with draws, three facilities before and a new fourth after (#313)."""
    rng = np.random.default_rng(313)
    units, groups, classes = ["A", "B", "C"], [ALL_RESIDENTS, "G"], ["car", "no_car"]
    n = 50
    coords = {Dim.UNIT: units, Dim.GROUP: groups, Dim.CAR_ACCESS_CLASS: classes}

    def weights(facilities: list[str]) -> IndexedValues:
        shape = (len(units), len(facilities), len(groups), len(classes), 1, n)
        return IndexedValues(
            rng.uniform(0, 1, shape),
            {
                Dim.UNIT: units,
                Dim.FACILITY: facilities,
                Dim.GROUP: groups,
                Dim.CAR_ACCESS_CLASS: classes,
                Dim.SERVICE: ["S"],
                Dim.SAMPLE: list(range(n)),
            },
            name="w",
        )

    def capacity(facilities: list[str]) -> IndexedValues:
        return IndexedValues(
            rng.uniform(50, 150, (len(facilities), 1, n)),
            {Dim.FACILITY: facilities, Dim.SERVICE: ["S"], Dim.SAMPLE: list(range(n))},
            name="c",
        )

    demand = IndexedValues(
        rng.uniform(10, 100, (len(units), len(groups), len(classes), 1, n)),
        {**coords, Dim.SERVICE: ["S"], Dim.SAMPLE: list(range(n))},
        name="d",
    )
    before, after = ["F1", "F2", "F3"], ["F1", "F2", "F3", "F4"]
    c0, w0, c1, w1 = capacity(before), weights(before), capacity(after), weights(after)
    causes = share_supply_change(demand, c0, w0, c1, w1)
    allocator = TwoStepAllocator()
    expected = (
        allocator.allocate(c1, demand, w1).supply.to_dataarray()
        - allocator.allocate(c0, demand, w0).supply.to_dataarray()
    )
    change = causes.change.to_dataarray()
    trip, hours = causes.trip.to_dataarray(), causes.hours.to_dataarray()
    np.testing.assert_allclose(change, expected.transpose(*change.dims), atol=1e-9)
    np.testing.assert_allclose(trip + hours, change, atol=1e-9)
    np.testing.assert_allclose(
        causes.capacity.to_dataarray() + causes.competition.to_dataarray(), hours, atol=1e-9
    )
