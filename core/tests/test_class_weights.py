"""``T₀`` by level, car-access classes and staff-travel services (Spec 01 R9, R11, R12).

Known answers KA-3 and KA-4 of Spec 01 §9, then the same rules on the demo travel times
(``data/synthetic/demo/hand_check_travel_times.csv``) with the most likely ``T₀`` of the demo
parameter set (DP-001).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from solidaritynode_core.accessibility import (
    NO_PUBLIC_TRANSPORT,
    CarAccessClass,
    MissingT0Error,
    ServiceTravel,
    T0Key,
    WhoTravels,
    access_weights,
    class_weights,
    cutoff_weight,
    resolve_t0,
    staff_weight,
)
from solidaritynode_core.model import IndexedValues, TransportMode
from solidaritynode_core.model.notation import Dim
from tests.fixtures import demo

WALK, CAR, PT = TransportMode.WALK, TransportMode.CAR, TransportMode.PUBLIC_TRANSPORT
RESIDENTS = ServiceTravel(WhoTravels.RESIDENTS, 30)
STAFF = ServiceTravel(WhoTravels.STAFF, 60)


def _times(
    walk: list[float], car: list[float], units: tuple[str, ...] = ("U1", "U2")
) -> IndexedValues:
    """Travel times to one facility F, dims (unit, facility, mode)."""
    values = np.array([[[w, c]] for w, c in zip(walk, car, strict=True)])
    return IndexedValues(
        values,
        {Dim.UNIT: list(units), Dim.FACILITY: ["F"], Dim.MODE: ["walk", "car"]},
        name="travel_time",
    )


# --- T₀ by level (R9) --------------------------------------------------------------------------

LEVELS = {
    T0Key(WALK): 30.0,
    T0Key(WALK, group="G-OLD"): 20.0,
    T0Key(WALK, service="S-SD"): 35.0,
    T0Key(WALK, group="G-OLD", service="S-SD"): 25.0,
    T0Key(CAR): 30.0,
}


@pytest.mark.parametrize(
    ("mode", "group", "service", "expected"),
    [
        (WALK, "G-OLD", "S-SD", 25.0),  # mode × group × service
        (WALK, "G-MOB", "S-SD", 35.0),  # mode × service before mode × group
        (WALK, "G-OLD", "S-HC", 20.0),  # mode × group
        (WALK, "G-MOB", "S-HC", 30.0),  # mode only
        (CAR, "G-OLD", "S-SD", 30.0),  # a car cell falls back to the car row
    ],
)
def test_t0_falls_back_from_service_to_group_to_mode(
    mode: TransportMode, group: str, service: str, expected: float
) -> None:
    assert resolve_t0(LEVELS, mode, group, service) == expected


def test_missing_t0_names_parameter_and_cell() -> None:
    with pytest.raises(
        MissingT0Error, match="t0_staff: no row for mode car, group None, service S-HC"
    ):
        resolve_t0({T0Key(WALK, service="S-HC"): 20.0}, CAR, None, "S-HC", parameter="t0_staff")


# --- KA-3: car-access classes (R11) ------------------------------------------------------------


def test_ka3_class_weights() -> None:
    """KA-3: walking T₀ 45, car T₀ 20; U1 at 0 / 0 min, U2 at 30 / 5 min; no public transport."""
    weights = access_weights(
        _times([0, 30], [0, 5]),
        groups=["ALL", "G"],
        services={"S": RESIDENTS},
        t0={T0Key(WALK): 45.0, T0Key(CAR): 20.0},
        t0_staff={},
    )
    assert weights.dims == (Dim.UNIT, Dim.FACILITY, Dim.GROUP, Dim.CAR_ACCESS_CLASS, Dim.SERVICE)
    assert weights.attrs["public_transport"] == NO_PUBLIC_TRANSPORT
    for group in ("ALL", "G"):
        assert (
            float(
                weights.sel(
                    unit="U1", facility="F", group=group, service="S", **{"class": "car"}
                ).to_numpy()
            )
            == 1.0
        )
        u2 = weights.sel(unit="U2", facility="F", group=group, service="S")
        assert float(u2.sel(**{"class": "car"}).to_numpy()) == pytest.approx(0.92181, abs=5e-6)
        assert float(u2.sel(**{"class": "no_car"}).to_numpy()) == pytest.approx(0.49358, abs=5e-6)


def test_no_car_class_uses_public_transport_when_it_is_better() -> None:
    classes = class_weights(walk=[0.2, 0.6], car=[0.9, 0.1], public_transport=[0.5, 0.3])
    np.testing.assert_allclose(classes[CarAccessClass.CAR], [0.9, 0.6])
    np.testing.assert_allclose(classes[CarAccessClass.NO_CAR], [0.5, 0.6])


def test_without_public_transport_the_no_car_class_walks() -> None:
    classes = class_weights(walk=[0.2, 0.6], car=[0.9, 0.1])
    np.testing.assert_allclose(classes[CarAccessClass.NO_CAR], [0.2, 0.6])


def test_public_transport_mode_is_recorded() -> None:
    times = IndexedValues(
        np.array([[[30.0, 5.0, 10.0]]]),
        {Dim.UNIT: ["U2"], Dim.FACILITY: ["F"], Dim.MODE: ["walk", "car", "public_transport"]},
        name="travel_time",
    )
    weights = access_weights(
        times,
        groups=["G"],
        services={"S": RESIDENTS},
        t0={T0Key(WALK): 45.0, T0Key(CAR): 20.0, T0Key(PT): 60.0},
        t0_staff={},
    )
    assert weights.attrs["public_transport"] == "timetables"
    no_car = float(
        weights.sel(
            unit="U2", facility="F", group="G", service="S", **{"class": "no_car"}
        ).to_numpy()
    )
    assert no_car > 0.49358  # the bus beats walking


# --- KA-4: staff travel (R12, OQ-52) -----------------------------------------------------------

STAFF_T0 = {T0Key(WALK, service="S"): 45.0, T0Key(CAR, service="S"): 20.0}


def test_ka4_staff_use_the_fastest_mode_for_every_group_and_class() -> None:
    """KA-4: staff T₀ 45 on foot and 20 by car; U2 takes the car weight 0.92181."""
    weights = access_weights(
        _times([0, 30], [0, 5]),
        groups=["ALL", "G"],
        services={"S": STAFF},
        t0={T0Key(WALK): 10.0, T0Key(CAR): 10.0},  # residents' T₀ play no part
        t0_staff=STAFF_T0,
    )
    u1 = weights.sel(unit="U1", facility="F", service="S").to_numpy()
    u2 = weights.sel(unit="U2", facility="F", service="S").to_numpy()
    np.testing.assert_allclose(u1, 1.0)
    np.testing.assert_allclose(u2, 0.92181, atol=5e-6)


def test_ka4_staff_walk_where_the_car_cannot_reach() -> None:
    """KA-4: with no road to U2, the staff walk: 0.49358 for every group and class."""
    weights = access_weights(
        _times([0, 30], [0, math.inf]),
        groups=["ALL", "G"],
        services={"S": STAFF},
        t0={},
        t0_staff=STAFF_T0,
    )
    np.testing.assert_allclose(
        weights.sel(unit="U2", facility="F", service="S").to_numpy(), 0.49358, atol=5e-6
    )


def test_staff_weight_is_the_largest_over_modes() -> None:
    np.testing.assert_allclose(staff_weight({WALK: [0.2, 0.7], CAR: [0.5, 0.1]}), [0.5, 0.7])
    with pytest.raises(ValueError, match="at least one mode"):
        staff_weight({})


def test_staff_service_needs_a_t0_per_mode() -> None:
    with pytest.raises(MissingT0Error, match="t0_staff: no row for mode car"):
        access_weights(
            _times([0, 30], [0, 5]),
            groups=["G"],
            services={"S": STAFF},
            t0={},
            t0_staff={T0Key(WALK, service="S"): 45.0},
        )


# --- Draws, the cut-off form and checks --------------------------------------------------------


def test_t0_draws_add_a_sample_dimension() -> None:
    weights = access_weights(
        _times([0, 30], [0, 5]),
        groups=["G"],
        services={"S": RESIDENTS},
        t0={T0Key(WALK): np.array([45.0, 30.0]), T0Key(CAR): 20.0},
        t0_staff={},
    )
    assert weights.dims[-1] is Dim.SAMPLE
    no_car = weights.sel(unit="U2", facility="F", group="G", service="S", **{"class": "no_car"})
    np.testing.assert_allclose(no_car.to_numpy(), [0.49358, 0.0], atol=5e-6)


def test_t0_draw_counts_must_match() -> None:
    with pytest.raises(ValueError, match="draws differ"):
        access_weights(
            _times([0, 30], [0, 5]),
            groups=["G"],
            services={"S": RESIDENTS},
            t0={T0Key(WALK): np.array([45.0, 30.0]), T0Key(CAR): np.array([20.0, 20.0, 20.0])},
            t0_staff={},
        )


def test_plain_cutoff_form() -> None:
    weights = access_weights(
        _times([0, 30], [0, 25]),
        groups=["G"],
        services={"S": RESIDENTS},
        t0={T0Key(WALK): 45.0, T0Key(CAR): 20.0},
        t0_staff={},
        weight=cutoff_weight,
    )
    u2 = weights.sel(unit="U2", facility="F", group="G", service="S").to_numpy()
    np.testing.assert_array_equal(u2, [1.0, 1.0])  # walking within 45 min counts fully


def test_travel_times_need_walk_and_car() -> None:
    times = IndexedValues(
        np.array([[[5.0]]]), {Dim.UNIT: ["U"], Dim.FACILITY: ["F"], Dim.MODE: ["walk"]}, name="t"
    )
    with pytest.raises(ValueError, match="walk and car"):
        access_weights(times, groups=["G"], services={}, t0={}, t0_staff={})


def test_visit_length_must_be_positive() -> None:
    with pytest.raises(ValueError, match="visit length"):
        ServiceTravel(WhoTravels.RESIDENTS, 0)


# --- Demo known answers (DP-001, most likely T₀) -----------------------------------------------


def _demo_times() -> IndexedValues:
    rows = [
        r for r in demo.read_csv("hand_check_travel_times.csv") if r["scenario_id"] == "baseline"
    ]
    rows = [r for r in rows if r.get("direction", "to_facility") == "to_facility"]
    units = sorted({r["unit_id"] for r in rows})
    facilities = sorted({r["facility_id"] for r in rows})
    modes = ["walk", "car"]
    values = np.full((len(units), len(facilities), len(modes)), np.inf)
    for r in rows:
        values[
            units.index(r["unit_id"]), facilities.index(r["facility_id"]), modes.index(r["mode"])
        ] = float(r["travel_time_min"])
    return IndexedValues(
        values, {Dim.UNIT: units, Dim.FACILITY: facilities, Dim.MODE: modes}, name="travel_time"
    )


def _demo_t0(parameter: str) -> dict[T0Key, float]:
    out = {}
    for r in demo.read_csv("parameters/values.csv"):
        if r["parameter"] == parameter:
            key = T0Key(TransportMode(r["mode"]), r["group_id"] or None, r["service_id"] or None)
            out[key] = float(r["most_likely"])
    return out


def _demo_services() -> dict[str, ServiceTravel]:
    return {
        r["service_id"]: ServiceTravel(WhoTravels(r["who_travels"]), float(r["visit_length_min"]))
        for r in demo.read_csv("parameters/services.csv")
    }


@pytest.fixture(scope="module")
def demo_weights() -> IndexedValues:
    return access_weights(
        _demo_times(),
        groups=["ALL", "G-OLD", "G-MOB", "G-LOW"],
        services=_demo_services(),
        t0=_demo_t0("t0"),
        t0_staff=_demo_t0("t0_staff"),
    )


@pytest.mark.parametrize(
    ("unit", "facility", "group", "service", "car", "no_car"),
    [
        # A1 → F3: 6.21 min on foot (6 min, 1 % uphill, OQ-36), 1 by car; T₀ 30 on foot (20 for
        # G-OLD), 30 by car. The way there alone: the mean of both ways is the model's.
        ("A1", "F3", "G-MOB", "S-SD", 0.99859, 0.94607),
        ("A1", "F3", "G-OLD", "S-SD", 0.99859, 0.88025),
        # A1 → F1: 31.5 min on foot (beyond T₀, weight 0), 5 by car.
        ("A1", "F1", "G-MOB", "S-SD", 0.96495, 0.0),
        # Home care: the staff drive (T₀ 30) or walk (T₀ 20), the larger weight for every class.
        ("A1", "F1", "G-OLD", "S-HC", 0.96495, 0.96495),
        ("A4", "F3", "ALL", "S-HC", 0.53815, 0.53815),
    ],
)
def test_demo_known_answers(
    demo_weights: IndexedValues,
    unit: str,
    facility: str,
    group: str,
    service: str,
    car: float,
    no_car: float,
) -> None:
    cell = demo_weights.sel(unit=unit, facility=facility, group=group, service=service)
    assert float(cell.sel(**{"class": "car"}).to_numpy()) == pytest.approx(car, abs=5e-6)
    assert float(cell.sel(**{"class": "no_car"}).to_numpy()) == pytest.approx(no_car, abs=5e-6)


def test_demo_car_class_never_below_no_car(demo_weights: IndexedValues) -> None:
    data = demo_weights.to_dataarray()
    assert (data.sel({"class": "car"}) >= data.sel({"class": "no_car"})).all()
