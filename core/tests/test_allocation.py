"""2SFCA allocation, supply and gap per car-access class (Spec 01 R19–R22, R13a; §9).

Known answers KA-2, KA-3, KA-3b and KA-6 of Spec 01 §9, the two-village example of OQ-51,
property tests on random synthetic inputs (conservation, monotonicity, bounds, order), and the
demo check "a unit beyond T₀ of every facility gets zero supply for that class" (A4 on foot).
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Sequence

import numpy as np
import pytest

from solidaritynode_core.accessibility import (
    ServiceTravel,
    T0Key,
    WhoTravels,
    access_weights,
)
from solidaritynode_core.capacity import (
    ALL_RESIDENTS,
    Allocation,
    TwoStepAllocator,
    split_by_car_access,
)
from solidaritynode_core.model import IndexedValues, TransportMode
from solidaritynode_core.model.notation import Dim
from solidaritynode_core.service_gap import ServiceGap, service_gap
from tests.fixtures import demo

WALK, CAR = TransportMode.WALK, TransportMode.CAR
ALLOCATOR = TwoStepAllocator()
TOL = 5e-4  # the spec gives three decimals


def _times(walk: Sequence[float], car: Sequence[float], units: Sequence[str]) -> IndexedValues:
    values = np.array([[[w, c]] for w, c in zip(walk, car, strict=True)])
    return IndexedValues(
        values, {Dim.UNIT: list(units), Dim.FACILITY: ["F"], Dim.MODE: ["walk", "car"]}, name="t"
    )


def _demand(per_unit: dict[str, dict[str, float]]) -> IndexedValues:
    """Demand of one service S: {unit: {group: value}}."""
    units = list(per_unit)
    groups = list(next(iter(per_unit.values())))
    values = np.array([[[per_unit[u][g]] for g in groups] for u in units])
    return IndexedValues(
        values, {Dim.UNIT: units, Dim.GROUP: groups, Dim.SERVICE: ["S"]}, name="estimated_demand"
    )


def _shares(shares: dict[str, float]) -> IndexedValues:
    return IndexedValues(list(shares.values()), {Dim.GROUP: list(shares)}, name="car_access_share")


def _capacity(value: float | Sequence[float]) -> IndexedValues:
    array = np.asarray(value, dtype=float)
    if array.ndim == 0:
        return IndexedValues([[value]], {Dim.FACILITY: ["F"], Dim.SERVICE: ["S"]}, name="c")
    coords: dict[Dim, Sequence[Hashable]] = {
        Dim.FACILITY: ["F"],
        Dim.SERVICE: ["S"],
        Dim.SAMPLE: list(range(len(array))),
    }
    return IndexedValues(array.reshape(1, 1, -1), coords, name="c")


def _run(
    times: IndexedValues,
    demand: IndexedValues,
    shares: IndexedValues,
    capacity: IndexedValues,
    *,
    t0_walk: float = 45.0,
    t0_car: float = 20.0,
    unit_of: dict[str, str] | None = None,
    core_units: Sequence[str] | None = None,
) -> tuple[Allocation, ServiceGap]:
    weights = access_weights(
        times,
        groups=list(demand.labels(Dim.GROUP)),
        services={"S": ServiceTravel(WhoTravels.RESIDENTS, 30)},
        t0={T0Key(WALK): t0_walk, T0Key(CAR): t0_car},
        t0_staff={},
    )
    by_class = split_by_car_access(demand, shares)
    allocation = ALLOCATOR.allocate(capacity, by_class, weights)
    gap = service_gap(by_class, allocation.supply, unit_of=unit_of, core_units=core_units)
    return allocation, gap


def _value(values: IndexedValues, **labels: Hashable) -> float:
    return float(
        values.sel(**{k.replace("klass", "class"): v for k, v in labels.items()}).to_numpy()
    )


KA_DEMAND = {"U1": {ALL_RESIDENTS: 100.0, "G": 20.0}, "U2": {ALL_RESIDENTS: 100.0, "G": 20.0}}


# --- Known answers ----------------------------------------------------------------------------


def test_ka2_two_units_walking_only() -> None:
    """KA-2: one facility of 100, units at 0 and 30 min on foot, T₀ = 45, no car."""
    allocation, gap = _run(
        _times([0, 30], [math.inf, math.inf], ["U1", "U2"]),
        _demand(KA_DEMAND),
        _shares({ALL_RESIDENTS: 0.0, "G": 0.0}),
        _capacity(100.0),
    )
    assert _value(allocation.ratio, facility="F", service="S") == pytest.approx(0.669534, abs=1e-6)
    supply = gap.supply_by_class
    assert _value(
        supply, unit="U1", group=ALL_RESIDENTS, klass="no_car", service="S"
    ) == pytest.approx(66.953, abs=TOL)
    assert _value(
        supply, unit="U2", group=ALL_RESIDENTS, klass="no_car", service="S"
    ) == pytest.approx(33.047, abs=TOL)
    assert _value(supply, unit="U1", group="G", klass="no_car", service="S") == pytest.approx(
        13.391, abs=TOL
    )
    assert _value(supply, unit="U2", group="G", klass="no_car", service="S") == pytest.approx(
        6.609, abs=TOL
    )
    assert _value(gap.gap, unit="U1", group="G", service="S") == pytest.approx(6.609, abs=TOL)
    assert _value(gap.gap, unit="U2", group="G", service="S") == pytest.approx(13.391, abs=TOL)
    assert _value(gap.gap_ratio, unit="U1", group="G", service="S") == pytest.approx(
        0.3305, abs=1e-4
    )
    assert _value(gap.gap_ratio, unit="U2", group="G", service="S") == pytest.approx(
        0.6695, abs=1e-4
    )
    assert allocation.unreached == ()


def test_ka3_car_access_classes() -> None:
    """KA-3: car times 0 and 5 min with car T₀ 20; ā = 0.5, a_g = 0.3."""
    allocation, gap = _run(
        _times([0, 30], [0, 5], ["U1", "U2"]),
        _demand(KA_DEMAND),
        _shares({ALL_RESIDENTS: 0.5, "G": 0.3}),
        _capacity(100.0),
    )
    assert _value(allocation.ratio, facility="F", service="S") == pytest.approx(0.585586, abs=1e-6)
    everyone = gap.supply_by_class.sel(group=ALL_RESIDENTS, service="S").to_dataarray().sum("class")
    np.testing.assert_allclose(everyone.sel(unit=["U1", "U2"]).values, [58.559, 41.441], atol=TOL)
    # (supply, gap) per class, then the group gap and ratio (Spec 01 §9, KA-3).
    classes = {
        ("U1", "car"): (3.514, 2.486),
        ("U1", "no_car"): (8.198, 5.802),
        ("U2", "car"): (3.239, 2.761),
        ("U2", "no_car"): (4.046, 9.954),
    }
    for (unit, klass), (s, g) in classes.items():
        cell = {"unit": unit, "group": "G", "klass": klass, "service": "S"}
        assert _value(gap.supply_by_class, **cell) == pytest.approx(s, abs=TOL)
        assert _value(gap.gap_by_class, **cell) == pytest.approx(g, abs=TOL)
    for unit, group_gap, ratio in (("U1", 8.288, 0.4144), ("U2", 12.715, 0.6357)):
        assert _value(gap.gap, unit=unit, group="G", service="S") == pytest.approx(
            group_gap, abs=TOL
        )
        assert _value(gap.gap_ratio, unit=unit, group="G", service="S") == pytest.approx(
            ratio, abs=1e-4
        )


def test_ka3b_a_surplus_of_one_class_does_not_offset_the_other() -> None:
    """KA-3b: capacity 200; U2's car class has a surplus, the group gap is the no-car gap."""
    allocation, gap = _run(
        _times([0, 30], [0, 5], ["U1", "U2"]),
        _demand(KA_DEMAND),
        _shares({ALL_RESIDENTS: 0.5, "G": 0.3}),
        _capacity(200.0),
    )
    assert _value(allocation.ratio, facility="F", service="S") == pytest.approx(1.171172, abs=1e-6)
    cell = {"unit": "U2", "group": "G", "service": "S"}
    assert _value(gap.supply_by_class, klass="car", **cell) == pytest.approx(6.478, abs=TOL)
    assert _value(gap.supply_by_class, klass="no_car", **cell) == pytest.approx(8.093, abs=TOL)
    assert _value(gap.gap_by_class, klass="car", **cell) == 0.0
    assert _value(gap.gap, **cell) == pytest.approx(5.907, abs=TOL)  # not 5.430


def test_ka6_buffer_unit_competes_but_has_no_result_row() -> None:
    """KA-6: KA-2 with U2 in the buffer: U1's values are unchanged, no row for U2."""
    args = (
        _times([0, 30], [math.inf, math.inf], ["U1", "U2"]),
        _demand(KA_DEMAND),
        _shares({ALL_RESIDENTS: 0.0, "G": 0.0}),
        _capacity(100.0),
    )
    _, everything = _run(*args)
    _, core = _run(*args, core_units=["U1"])
    assert core.gap.labels(Dim.UNIT) == ("U1",)
    np.testing.assert_allclose(
        core.gap.to_numpy(), everything.gap.sel(unit="U1").to_numpy()[np.newaxis]
    )
    assert _value(core.gap, unit="U1", group="G", service="S") == pytest.approx(6.609, abs=TOL)


def test_two_villages_gap_is_the_sum_over_origins() -> None:
    """OQ-51 example: two villages of 50, 80 places that only one village reaches: 50 unmet."""
    _, gap = _run(
        _times([0, math.inf], [math.inf, math.inf], ["V1", "V2"]),
        _demand({"V1": {ALL_RESIDENTS: 50.0}, "V2": {ALL_RESIDENTS: 50.0}}),
        _shares({ALL_RESIDENTS: 0.0}),
        _capacity(80.0),
        unit_of={"V1": "U", "V2": "U"},
    )
    assert gap.gap.labels(Dim.UNIT) == ("U",)
    assert _value(
        gap.supply_by_class, unit="U", group=ALL_RESIDENTS, klass="no_car", service="S"
    ) == pytest.approx(80.0)
    assert _value(gap.gap, unit="U", group=ALL_RESIDENTS, service="S") == pytest.approx(
        50.0
    )  # not 20
    assert _value(gap.gap_ratio, unit="U", group=ALL_RESIDENTS, service="S") == pytest.approx(0.5)


def test_one_origin_per_unit_is_the_same_as_no_origins() -> None:
    args = (
        _times([0, 30], [0, 5], ["U1", "U2"]),
        _demand(KA_DEMAND),
        _shares({ALL_RESIDENTS: 0.5, "G": 0.3}),
        _capacity(100.0),
    )
    _, plain = _run(*args)
    _, origins = _run(*args, unit_of={"U1": "U1", "U2": "U2"})
    np.testing.assert_array_equal(plain.gap.to_numpy(), origins.gap.to_numpy())


def test_unreached_facility_allocates_nothing_and_is_reported() -> None:
    allocation, gap = _run(
        _times([90, 120], [math.inf, math.inf], ["U1", "U2"]),
        _demand(KA_DEMAND),
        _shares({ALL_RESIDENTS: 0.0, "G": 0.0}),
        _capacity(100.0),
    )
    assert allocation.unreached == (("F", "S"),)
    assert _value(allocation.ratio, facility="F", service="S") == 0.0
    assert float(gap.supply_by_class.to_numpy().sum()) == 0.0


def test_zero_demand_ratio_is_not_computable() -> None:
    _, gap = _run(
        _times([0, 30], [0, 5], ["U1", "U2"]),
        _demand({"U1": {ALL_RESIDENTS: 100.0, "G": 0.0}, "U2": {ALL_RESIDENTS: 100.0, "G": 20.0}}),
        _shares({ALL_RESIDENTS: 0.5, "G": 0.3}),
        _capacity(100.0),
    )
    assert math.isnan(_value(gap.gap_ratio, unit="U1", group="G", service="S"))
    assert _value(gap.gap, unit="U1", group="G", service="S") == 0.0


def test_capacity_draws_carry_a_sample_dimension() -> None:
    allocation, gap = _run(
        _times([0, 30], [math.inf, math.inf], ["U1", "U2"]),
        _demand(KA_DEMAND),
        _shares({ALL_RESIDENTS: 0.0, "G": 0.0}),
        _capacity([100.0, 50.0]),
    )
    assert gap.gap.dims[-1] is Dim.SAMPLE
    np.testing.assert_allclose(
        allocation.ratio.sel(facility="F", service="S").to_numpy(), [0.669534, 0.334767], atol=1e-6
    )


def test_inputs_are_checked() -> None:
    by_class = split_by_car_access(_demand({"U1": {"G": 1.0}}), _shares({"G": 0.5}))
    weights = access_weights(
        _times([0], [0], ["U1"]),
        groups=["G"],
        services={"S": ServiceTravel(WhoTravels.RESIDENTS, 30)},
        t0={T0Key(WALK): 45.0, T0Key(CAR): 20.0},
        t0_staff={},
    )
    with pytest.raises(ValueError, match="all-residents group"):
        ALLOCATOR.allocate(_capacity(10.0), by_class, weights)
    with pytest.raises(ValueError, match=r"in \[0, 1\]"):
        split_by_car_access(_demand({"U1": {"G": 1.0}}), _shares({"G": 1.5}))
    with pytest.raises(ValueError, match="without a unit"):
        service_gap(by_class, by_class, unit_of={})


# --- Properties on random synthetic inputs (Spec 01 §9) --------------------------------------


def _random_case(
    rng: np.random.Generator, n_units: int = 6, n_facilities: int = 3
) -> tuple[IndexedValues, IndexedValues, IndexedValues, IndexedValues]:
    units = [f"U{i}" for i in range(n_units)]
    facilities = [f"F{j}" for j in range(n_facilities)]
    walk = rng.uniform(0, 60, (n_units, n_facilities))
    car = rng.uniform(0, 25, (n_units, n_facilities))
    times = IndexedValues(
        np.stack([walk, car], axis=-1),
        {Dim.UNIT: units, Dim.FACILITY: facilities, Dim.MODE: ["walk", "car"]},
        name="t",
    )
    total = rng.uniform(50, 200, n_units)
    group = total * rng.uniform(0.05, 0.5, n_units)
    demand = IndexedValues(
        np.stack([total, group], axis=1)[..., np.newaxis],
        {Dim.UNIT: units, Dim.GROUP: [ALL_RESIDENTS, "G"], Dim.SERVICE: ["S"]},
        name="d",
    )
    capacity = IndexedValues(
        rng.uniform(20, 200, (n_facilities, 1)),
        {Dim.FACILITY: facilities, Dim.SERVICE: ["S"]},
        name="c",
    )
    shares = _shares(
        {ALL_RESIDENTS: float(rng.uniform(0.3, 0.8)), "G": float(rng.uniform(0.1, 0.6))}
    )
    return times, demand, shares, capacity


def _weights(times: IndexedValues, groups: Sequence[str]) -> IndexedValues:
    return access_weights(
        times,
        groups=list(groups),
        services={"S": ServiceTravel(WhoTravels.RESIDENTS, 30)},
        t0={T0Key(WALK): 45.0, T0Key(CAR): 20.0},
        t0_staff={},
    )


SEEDS = range(20)


@pytest.mark.parametrize("seed", SEEDS)
def test_conservation_and_bounds(seed: int) -> None:
    times, demand, shares, capacity = _random_case(np.random.default_rng(seed))
    allocation, gap = _run(times, demand, shares, capacity)
    everyone = gap.supply_by_class.sel(group=ALL_RESIDENTS).to_numpy().sum()
    reached = [f for f in capacity.labels(Dim.FACILITY) if (f, "S") not in allocation.unreached]
    expected = sum(float(capacity.sel(facility=f, service="S").to_numpy()) for f in reached)
    assert everyone == pytest.approx(expected, rel=1e-9)  # R20
    sg, d = gap.gap.to_numpy(), gap.demand_by_class.to_dataarray().sum("class").values
    assert ((sg >= 0) & (sg <= d + 1e-9)).all()
    ratio = gap.gap_ratio.to_numpy()
    assert ((ratio >= 0) & (ratio <= 1 + 1e-12)).all()


@pytest.mark.parametrize("seed", SEEDS)
def test_more_capacity_never_lowers_supply_or_raises_gap(seed: int) -> None:
    rng = np.random.default_rng(seed)
    times, demand, shares, capacity = _random_case(rng)
    _, before = _run(times, demand, shares, capacity)
    raised = capacity.to_numpy().copy()
    raised[rng.integers(raised.shape[0]), 0] *= 1.5
    more = IndexedValues(raised, {d: capacity.labels(d) for d in capacity.dims}, name="c")
    _, after = _run(times, demand, shares, more)
    assert (after.supply_by_class.to_numpy() >= before.supply_by_class.to_numpy() - 1e-9).all()
    assert (after.gap.to_numpy() <= before.gap.to_numpy() + 1e-9).all()


@pytest.mark.parametrize("seed", SEEDS)
def test_a_new_facility_never_lowers_supply(seed: int) -> None:
    rng = np.random.default_rng(seed)
    times, demand, shares, capacity = _random_case(rng, n_facilities=3)
    units, facilities = times.labels(Dim.UNIT), times.labels(Dim.FACILITY)
    first = IndexedValues(
        times.to_numpy()[:, :2, :],
        {Dim.UNIT: units, Dim.FACILITY: facilities[:2], Dim.MODE: ["walk", "car"]},
        name="t",
    )
    fewer = IndexedValues(
        capacity.to_numpy()[:2], {Dim.FACILITY: facilities[:2], Dim.SERVICE: ["S"]}, name="c"
    )
    _, before = _run(first, demand, shares, fewer)
    _, after = _run(times, demand, shares, capacity)
    assert (after.supply_by_class.to_numpy() >= before.supply_by_class.to_numpy() - 1e-9).all()


@pytest.mark.parametrize("seed", SEEDS)
def test_more_group_demand_never_lowers_its_gap_and_keeps_its_ratio(seed: int) -> None:
    rng = np.random.default_rng(seed)
    times, demand, shares, capacity = _random_case(rng)
    _, before = _run(times, demand, shares, capacity)
    values = demand.to_numpy().copy()
    values[:, 1, :] *= 1.2  # group G up, all residents fixed
    more = IndexedValues(values, {d: demand.labels(d) for d in demand.dims}, name="d")
    _, after = _run(times, more, shares, capacity)
    g_before = before.gap.sel(group="G").to_numpy()
    g_after = after.gap.sel(group="G").to_numpy()
    assert (g_after >= g_before - 1e-9).all()
    np.testing.assert_allclose(
        after.gap_ratio.sel(group="G").to_numpy(),
        before.gap_ratio.sel(group="G").to_numpy(),
        atol=1e-12,
    )


@pytest.mark.parametrize("seed", SEEDS)
def test_results_do_not_depend_on_order(seed: int) -> None:
    rng = np.random.default_rng(seed)
    times, demand, shares, capacity = _random_case(rng)
    _, base = _run(times, demand, shares, capacity)
    perm = rng.permutation(len(times.labels(Dim.UNIT)))
    units = [times.labels(Dim.UNIT)[i] for i in perm]
    shuffled_times = IndexedValues(
        times.to_numpy()[perm],
        {Dim.UNIT: units, Dim.FACILITY: times.labels(Dim.FACILITY), Dim.MODE: ["walk", "car"]},
        name="t",
    )
    shuffled_demand = IndexedValues(
        demand.to_numpy()[perm],
        {Dim.UNIT: units, Dim.GROUP: demand.labels(Dim.GROUP), Dim.SERVICE: ["S"]},
        name="d",
    )
    _, other = _run(shuffled_times, shuffled_demand, shares, capacity)
    for unit in base.gap.labels(Dim.UNIT):
        np.testing.assert_allclose(
            other.gap.sel(unit=unit).to_numpy(), base.gap.sel(unit=unit).to_numpy(), atol=1e-9
        )


# --- Demo: A4 is beyond T₀ of every facility on foot -------------------------------------------


def test_demo_unit_beyond_t0_on_foot_gets_no_supply_without_a_car() -> None:
    rows = [
        r
        for r in demo.read_csv("hand_check_travel_times.csv")
        if r["scenario_id"] == "baseline" and r["direction"] == "to_facility"
    ]
    units = sorted({r["unit_id"] for r in rows})
    facilities = sorted({r["facility_id"] for r in rows})
    values = np.full((len(units), len(facilities), 2), np.inf)
    for r in rows:
        mode = ["walk", "car"].index(r["mode"])
        values[units.index(r["unit_id"]), facilities.index(r["facility_id"]), mode] = float(
            r["travel_time_min"]
        )
    times = IndexedValues(
        values, {Dim.UNIT: units, Dim.FACILITY: facilities, Dim.MODE: ["walk", "car"]}, name="t"
    )
    assert (times.sel(unit="A4", mode="walk").to_numpy() > 30).all()  # demo walking T₀ is 30
    demand = IndexedValues(
        np.full((len(units), 1, 1), 10.0),
        {Dim.UNIT: units, Dim.GROUP: [ALL_RESIDENTS], Dim.SERVICE: ["S"]},
        name="d",
    )
    capacity = IndexedValues(
        np.full((len(facilities), 1), 50.0),
        {Dim.FACILITY: facilities, Dim.SERVICE: ["S"]},
        name="c",
    )
    _, gap = _run(times, demand, _shares({ALL_RESIDENTS: 0.7}), capacity, t0_walk=30.0, t0_car=30.0)
    cell = {"unit": "A4", "group": ALL_RESIDENTS, "service": "S"}
    assert _value(gap.supply_by_class, klass="no_car", **cell) == 0.0
    assert _value(gap.gap_by_class, klass="no_car", **cell) == pytest.approx(3.0)  # 10 × 0.3
    assert _value(gap.supply_by_class, klass="car", **cell) > 0.0
