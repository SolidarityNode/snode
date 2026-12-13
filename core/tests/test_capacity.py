"""Physical and functional capacity: bottleneck rule, source ladder, throughput check.

Spec 01 R15–R18 and KA-5 (OQ-42, amended 2026-12-10: actual facility data rank before the
municipality's declaration), then the demo (DP-001) at the central values of its parameter set.
"""

from __future__ import annotations

import pytest

from solidaritynode_core.capacity import (
    DECLARED_MAXIMUM,
    RULE,
    SOURCE_LADDER,
    CapacityComponent,
    FacilityServiceInputs,
    SourceLevel,
    capacity_from_inputs,
)
from solidaritynode_core.model import parse_opening_hours
from solidaritynode_core.model.opening_hours import WEEKDAYS
from tests.fixtures import demo

PLACES = CapacityComponent.PLACES
STAFF = CapacityComponent.STAFF_HOURS
HOURS = CapacityComponent.OPENING_HOURS
FD, DE, RE, EX = (
    SourceLevel.FACILITY_DATA,
    SourceLevel.DECLARED,
    SourceLevel.REGULATORY,
    SourceLevel.EXPERT,
)


def _home_care(
    staff_hours: float,
    *,
    level: SourceLevel = FD,
    declared: float | None = None,
    declared_level: SourceLevel | None = None,
    throughput: float | None = None,
) -> FacilityServiceInputs:
    return FacilityServiceInputs(
        "F",
        "HC",
        {STAFF: staff_hours},
        {STAFF: level},
        declared_max_week=declared,
        declared_level=declared_level,
        throughput_week=throughput,
    )


def _one(row: FacilityServiceInputs, productivity: float = 1.0, availability: float = 1.0):  # type: ignore[no-untyped-def]
    return capacity_from_inputs(
        [row],
        components={"HC": [STAFF]},
        productivity={("HC", STAFF): productivity},
        availability={("F", "HC"): availability},
    )


def _value(values, facility: str = "F", service: str = "HC") -> float:  # type: ignore[no-untyped-def]
    return float(values.sel(facility=facility, service=service).to_numpy())


# --- KA-5 -------------------------------------------------------------------------------------


def test_ka5_bottleneck_staff_plus_one_throughput_and_availability() -> None:
    """KA-5: 4 workers × 30 h × 1 = 120; +1 worker = 150; throughput 160 warns; A = 0.8 → 96."""
    result = _one(_home_care(4 * 30, throughput=160), availability=0.8)
    assert _value(result.physical) == 120
    assert _value(result.functional) == pytest.approx(96)
    (warning,) = result.warnings
    assert (warning.facility, warning.service, warning.throughput_week) == ("F", "HC", 160)
    assert warning.share_of_draws == 1.0
    (explanation,) = result.explanations
    assert (explanation.source, explanation.bottleneck) == (RULE, STAFF)

    plus_one = _one(_home_care(5 * 30, throughput=160))
    assert _value(plus_one.physical) == 150  # +25 %
    assert len(plus_one.warnings) == 1


def test_bottleneck_is_the_smallest_component() -> None:
    row = FacilityServiceInputs(
        "F", "DC", {PLACES: 20, STAFF: 100, HOURS: 40}, {PLACES: FD, STAFF: FD, HOURS: FD}
    )
    result = capacity_from_inputs(
        [row],
        components={"DC": [PLACES, STAFF, HOURS]},
        productivity={("DC", PLACES): 5.0, ("DC", STAFF): 1.5, ("DC", HOURS): 2.0},
        availability={("F", "DC"): 1.0},
    )
    assert _value(result.physical, service="DC") == 80  # min(100, 150, 80)
    assert result.explanations[0].bottleneck is HOURS


# --- Source ladder: facility data > declaration > regulatory > expert ------------------------


def test_ladder_order() -> None:
    assert SOURCE_LADDER == (FD, DE, RE, EX)


@pytest.mark.parametrize(
    ("rule_level", "declared_level", "expected", "source"),
    [
        (FD, DE, 132.0, RULE),  # facility data beat the municipality's declaration
        (FD, RE, 132.0, RULE),  # demo F4 home care
        (FD, FD, 140.0, DECLARED_MAXIMUM),  # tie: the declared maximum is kept
        (DE, DE, 140.0, DECLARED_MAXIMUM),
        (EX, RE, 140.0, DECLARED_MAXIMUM),  # the rule rests on an expert estimate
    ],
)
def test_declared_maximum_against_the_rule(
    rule_level: SourceLevel, declared_level: SourceLevel, expected: float, source: str
) -> None:
    result = _one(
        _home_care(165, level=rule_level, declared=140, declared_level=declared_level),
        productivity=0.8,
    )
    assert _value(result.physical) == pytest.approx(expected)
    (explanation,) = result.explanations
    assert explanation.source == source
    assert explanation.rule_level is rule_level


def test_rule_takes_the_level_of_its_weakest_input() -> None:
    row = FacilityServiceInputs(
        "F",
        "SD",
        {STAFF: 35, HOURS: 30},
        {STAFF: EX, HOURS: FD},
        declared_max_week=50,
        declared_level=RE,
    )
    result = capacity_from_inputs(
        [row],
        components={"SD": [STAFF, HOURS]},
        productivity={("SD", STAFF): 2.0, ("SD", HOURS): 2.0},
        availability={("F", "SD"): 1.0},
    )
    (explanation,) = result.explanations
    assert explanation.rule_level is EX
    assert (explanation.source, _value(result.physical, service="SD")) == (DECLARED_MAXIMUM, 50)


# --- Draws and checks --------------------------------------------------------------------------


def test_draws_carry_a_sample_dimension_and_the_warning_share() -> None:
    result = capacity_from_inputs(
        [_home_care(120, throughput=110)],
        components={"HC": [STAFF]},
        productivity={("HC", STAFF): [0.8, 1.0, 1.2]},  # 96, 120, 144
        availability={("F", "HC"): [0.5, 1.0, 1.0]},
    )
    assert result.physical.dims[-1].value == "sample"
    assert result.physical.sel(facility="F", service="HC").to_numpy().tolist() == pytest.approx(
        [96, 120, 144]
    )
    assert result.functional.sel(facility="F", service="HC").to_numpy().tolist() == pytest.approx(
        [48, 120, 144]
    )
    (warning,) = result.warnings
    assert warning.share_of_draws == pytest.approx(1 / 3)


def test_inputs_are_checked() -> None:
    with pytest.raises(ValueError, match="needs its source level"):
        _home_care(100, declared=140)
    with pytest.raises(ValueError, match="must not be negative"):
        _home_care(-1)
    with pytest.raises(ValueError, match="no source level"):
        FacilityServiceInputs("F", "HC", {STAFF: 10}, {})
    with pytest.raises(ValueError, match=r"in \[0, 1\]"):
        _one(_home_care(100), availability=1.2)
    with pytest.raises(ValueError, match="no input for"):
        capacity_from_inputs(
            [_home_care(100)],
            components={"HC": [PLACES]},
            productivity={("HC", PLACES): 1.0},
            availability={("F", "HC"): 1.0},
        )
    with pytest.raises(ValueError, match="given twice"):
        capacity_from_inputs(
            [_home_care(100), _home_care(100)],
            components={"HC": [STAFF]},
            productivity={("HC", STAFF): 1.0},
            availability={("F", "HC"): 1.0},
        )


# --- Demo (DP-001), central values -------------------------------------------------------------


def _central(row: dict[str, str]) -> float:
    return float(row["most_likely"] or row["median"] or row["value"])


@pytest.fixture(scope="module")
def demo_capacity():  # type: ignore[no-untyped-def]
    config = {r["service_id"]: r for r in demo.read_csv("parameters/services.csv")}
    components = {
        s: [c for c in CapacityComponent if r[f"uses_{c.value}"] == "true"]
        for s, r in config.items()
    }
    values = demo.read_csv("parameters/values.csv")
    productivity = {
        (r["service_id"], CapacityComponent(r["component"])): _central(r)
        for r in values
        if r["parameter"] == "productivity"
    }
    availability_rows = {
        r["facility_id"]: _central(r) for r in values if r["parameter"] == "availability"
    }
    rows, availability = [], {}
    for r in demo.read_csv("facility_services.csv"):
        pattern = parse_opening_hours(r["opening_hours"])
        weekly = sum(pattern.minutes_open(d) for d in WEEKDAYS) / 60
        rows.append(
            FacilityServiceInputs(
                r["facility_id"],
                r["service_id"],
                {PLACES: float(r["places"]), STAFF: float(r["staff_hours_week"]), HOURS: weekly},
                {
                    PLACES: SourceLevel(r["places_source"]),
                    STAFF: SourceLevel(r["staff_source"]),
                    HOURS: SourceLevel(r["hours_source"]),
                },
                declared_max_week=float(r["declared_max_week"]) if r["declared_max_week"] else None,
                declared_level=SourceLevel(r["declared_source"]) if r["declared_source"] else None,
                throughput_week=float(r["throughput"]),
            )
        )
        facility = r["facility_id"]
        availability[(facility, r["service_id"])] = availability_rows.get(
            facility, availability_rows[""]
        )
    return capacity_from_inputs(
        rows, components=components, productivity=productivity, availability=availability
    )


@pytest.mark.parametrize(
    ("facility", "service", "physical", "functional", "bottleneck"),
    [
        ("F1", "S-HC", 130 * 0.8, 104 * 0.9, STAFF),  # 104 hours; 93.6
        ("F1", "S-SD", 60 * 2, 120 * 0.9, HOURS),  # min(70 × 2, 60 × 2) = 120
        ("F2", "S-SD", 45 * 2, 90 * 0.75, STAFF),  # min(45 × 2, 50 × 2) = 90; F2 availability 0.75
        ("F3", "S-HC", 90 * 0.8, 72 * 0.9, STAFF),
        ("F4", "S-HC", 105 * 0.8, 84 * 0.9, STAFF),  # declared 140 is regulatory: rule kept
        ("F4", "S-SD", 50 * 2, 100 * 0.9, HOURS),  # min(55 × 2, 50 × 2) = 100
    ],
)
def test_demo_known_answers(  # type: ignore[no-untyped-def]
    demo_capacity,
    facility: str,
    service: str,
    physical: float,
    functional: float,
    bottleneck: CapacityComponent,
) -> None:
    assert _value(demo_capacity.physical, facility, service) == pytest.approx(physical)
    assert _value(demo_capacity.functional, facility, service) == pytest.approx(functional)
    explanation = next(
        e for e in demo_capacity.explanations if (e.facility, e.service) == (facility, service)
    )
    assert (explanation.source, explanation.bottleneck) == (RULE, bottleneck)


def test_demo_only_f2_desk_delivers_more_than_capacity(demo_capacity) -> None:  # type: ignore[no-untyped-def]
    assert [(w.facility, w.service) for w in demo_capacity.warnings] == [("F2", "S-SD")]


def test_demo_f4_desk_rule_rests_on_an_expert_estimate(demo_capacity) -> None:  # type: ignore[no-untyped-def]
    explanation = next(
        e for e in demo_capacity.explanations if (e.facility, e.service) == ("F4", "S-SD")
    )
    assert explanation.level is EX  # staff from an expert, hours from facility data
