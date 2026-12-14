"""Demand coverage per mode and the nearest facility (Spec 01 R14; OQ-46).

Known answer KA-2 of Spec 01 §9 read as coverage: one facility of capacity 100, U1 at 0 min and
U2 at 30 min on foot, ``T₀ = 45``, all-residents demand 100 and 100. ``R = 100 / (100 + 100 ·
0.49358) = 0.669534``, so U1 covers ``R · 1`` and U2 ``R · 0.49358`` of its demand (KA-7 uses
the same ``R``). Also: modes are kept apart, draws are carried, and the nearest facility is the
one with the shortest outward time.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from solidaritynode_core.accessibility import (
    COVERAGE_THRESHOLDS,
    T0Key,
    coverage_category,
    demand_coverage,
    mode_weights,
    nearest_facility,
)
from solidaritynode_core.capacity import TwoStepAllocator, split_by_car_access
from solidaritynode_core.model import IndexedValues, TransportMode
from solidaritynode_core.model.notation import Dim

WALK, CAR = TransportMode.WALK, TransportMode.CAR
R_KA2 = 100 / (100 + 100 * 0.49358)


def _times() -> IndexedValues:
    """KA-3 times: walking 0 and 30 min, car 0 and 5 min."""
    return IndexedValues(
        np.array([[[0.0, 0.0]], [[30.0, 5.0]]]),
        {Dim.UNIT: ["U1", "U2"], Dim.FACILITY: ["F"], Dim.MODE: ["walk", "car"]},
        name="t",
    )


def _ratio(value: float | list[float]) -> IndexedValues:
    array = np.asarray(value, dtype=float)
    coords = {Dim.FACILITY: ["F"], Dim.SERVICE: ["S"]}
    if array.ndim:
        return IndexedValues(
            array.reshape(1, 1, -1), {**coords, Dim.SAMPLE: list(range(array.size))}, name="r"
        )
    return IndexedValues(array.reshape(1, 1), coords, name="r")


def test_mode_weights_keep_the_modes_apart() -> None:
    w = mode_weights(
        _times(), groups=["ALL"], services=["S"], t0={T0Key(WALK): 45.0, T0Key(CAR): 20.0}
    ).to_dataarray()
    assert w.dims == ("unit", "facility", "group", "mode", "service")
    u2 = w.sel(unit="U2", facility="F", group="ALL", service="S")
    assert float(u2.sel(mode="walk")) == pytest.approx(0.49358, abs=5e-5)
    assert float(u2.sel(mode="car")) == pytest.approx(0.92181, abs=5e-5)


def test_ka2_demand_coverage_on_foot() -> None:
    """KA-2: the allocator's R, then coverage R · w per unit (OQ-46 decision 1)."""
    times = IndexedValues(
        np.array([[[0.0]], [[30.0]]]),
        {Dim.UNIT: ["U1", "U2"], Dim.FACILITY: ["F"], Dim.MODE: ["walk"]},
        name="t",
    )
    per_mode = mode_weights(times, groups=["ALL"], services=["S"], t0={T0Key(WALK): 45.0})
    demand = split_by_car_access(
        IndexedValues(
            np.array([[[100.0]], [[100.0]]]),
            {Dim.UNIT: ["U1", "U2"], Dim.GROUP: ["ALL"], Dim.SERVICE: ["S"]},
            name="d",
        ),
        IndexedValues([0.0], {Dim.GROUP: ["ALL"]}, name="a"),
    )
    w_walk = per_mode.to_dataarray().sel(mode="walk")
    classes = IndexedValues.from_dataarray(
        w_walk.expand_dims({Dim.CAR_ACCESS_CLASS.value: ["car", "no_car"]}).transpose(
            "unit", "facility", "group", Dim.CAR_ACCESS_CLASS.value, "service"
        )
    )
    allocation = TwoStepAllocator().allocate(
        IndexedValues(np.array([[100.0]]), {Dim.FACILITY: ["F"], Dim.SERVICE: ["S"]}, name="c"),
        demand,
        classes,
    )
    ratio = float(allocation.ratio.to_dataarray().sel(facility="F", service="S"))
    assert ratio == pytest.approx(0.669534, abs=1e-6)
    covered = demand_coverage(allocation.ratio, per_mode).to_dataarray()
    assert covered.dims == ("unit", "group", "mode", "service")
    assert covered.attrs["unit"] == "coverage"
    at = {"group": "ALL", "mode": "walk", "service": "S"}
    assert float(covered.sel(unit="U1", **at)) == pytest.approx(0.669534, abs=1e-6)
    assert float(covered.sel(unit="U2", **at)) == pytest.approx(R_KA2 * 0.49358, abs=5e-5)


def test_coverage_carries_draws_and_can_exceed_one() -> None:
    per_mode = mode_weights(
        _times(), groups=["ALL"], services=["S"], t0={T0Key(WALK): 45.0, T0Key(CAR): 20.0}
    )
    covered = demand_coverage(_ratio([0.5, 1.5]), per_mode).to_dataarray()
    assert covered.dims[-1] == "sample"
    u1 = covered.sel(unit="U1", group="ALL", mode="car", service="S").values
    assert u1.tolist() == pytest.approx([0.5, 1.5])  # above 1: spare capacity


def test_coverage_refuses_labels_that_differ() -> None:
    per_mode = mode_weights(
        _times(), groups=["ALL"], services=["S"], t0={T0Key(WALK): 45.0, T0Key(CAR): 20.0}
    )
    other = IndexedValues(np.array([[1.0]]), {Dim.FACILITY: ["G"], Dim.SERVICE: ["S"]}, name="r")
    with pytest.raises(ValueError, match="facility"):
        demand_coverage(other, per_mode)


def test_nearest_facility_by_outward_time() -> None:
    best = nearest_facility({"F1": 30.0, "F2": 12.0, "F3": math.inf}, {"F1": 25.0, "F2": 15.0})
    assert best is not None
    assert (best.facility, best.outward_min, best.return_min) == ("F2", 12.0, 15.0)
    assert nearest_facility({"F1": math.inf}, {}) is None
    no_way_back = nearest_facility({"F1": 5.0}, {})
    assert no_way_back is not None
    assert no_way_back.return_min == math.inf


def test_coverage_categories_mirror_the_gap_thresholds() -> None:
    """OQ-46 decision 6: 70 % and 90 %, the mirror of the OQ-7 gap thresholds 30 % and 10 %."""
    assert pytest.approx((0.7, 0.9)) == COVERAGE_THRESHOLDS
    assert coverage_category([0.69]).category == "below_70"
    assert coverage_category([0.7]).category == "70_to_90"
    assert coverage_category([0.9]).category == "at_least_90"
    assert coverage_category([1.4]).category == "at_least_90"  # spare capacity


def test_the_most_likely_category_is_the_one_with_most_draws() -> None:
    """Not the category of the median: here the median is 0.72, but most draws are below 70 %."""
    draws = [0.5, 0.6, 0.65, 0.72, 0.95, 0.96, 0.97]
    result = coverage_category(draws)
    assert result.category == "below_70"
    assert result.shares == pytest.approx((3 / 7, 1 / 7, 3 / 7))


def test_a_tie_goes_to_the_category_of_the_median_else_the_lower() -> None:
    # 2 below 70 %, 2 in 70–90 %, 1 above: the median (0.8) is in 70–90 %.
    assert coverage_category([0.5, 0.6, 0.8, 0.85, 0.95]).category == "70_to_90"
    # 3 below 70 %, 3 above 90 %: the median (0.775) is in neither, so the lower one.
    assert coverage_category([0.5, 0.95, 0.6, 0.96, 0.97, 0.4]).category == "below_70"


def test_coverage_category_needs_finite_draws() -> None:
    with pytest.raises(ValueError, match="finite"):
        coverage_category([0.5, float("nan")])
    with pytest.raises(ValueError, match="at least one"):
        coverage_category([])
