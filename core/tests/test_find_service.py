"""Finding a service: opening intervals and the suggested facility (ADR 0025; OQ-57; #239, #241)."""

from __future__ import annotations

import pytest

from solidaritynode_core.accessibility import (
    ServiceOption,
    Suggestion,
    coverage_burden,
    suggest_facility,
)
from solidaritynode_core.model import OpeningHoursError, parse_opening_hours

HOURS = parse_opening_hours("Mo-Fr 08:00-16:00; Sa 09:00-13:00")


@pytest.mark.parametrize(
    ("day", "at", "expected"),
    [
        ("mo", "07:59", False),
        ("mo", "08:00", True),  # open at the start of the interval
        ("mo", "15:59", True),
        ("mo", "16:00", False),  # closed at its end
        ("sa", "12:59", True),
        ("sa", "13:00", False),
        ("su", "10:00", False),  # a day no rule names is closed
    ],
)
def test_opening_interval_is_closed_at_its_end(day: str, at: str, expected: bool) -> None:
    assert HOURS.is_open_at(day, at) is expected


def test_split_day_is_closed_between_the_intervals() -> None:
    hours = parse_opening_hours("Mo 08:00-12:00,17:00-20:00")
    assert [hours.is_open_at("mo", t) for t in ("11:59", "12:00", "16:59", "17:00")] == [
        True,
        False,
        False,
        True,
    ]


def test_a_time_that_is_not_hh_mm_is_refused() -> None:
    with pytest.raises(OpeningHoursError):
        HOURS.is_open_at("mo", "8am")


def test_suggests_the_nearest_open_facility() -> None:
    options = [
        ServiceOption("F2", 20.0, True),
        ServiceOption("F1", 10.0, False),  # nearest, but closed
        ServiceOption("F3", 35.0, True),
    ]
    assert suggest_facility(options) == Suggestion("F2", False)


def test_a_facility_without_hours_is_not_excluded_and_an_unreachable_one_never_suggested() -> None:
    options = [
        ServiceOption("F1", None, True),
        ServiceOption("F2", float("inf"), None),
        ServiceOption("F3", 40.0, None),
    ]
    assert suggest_facility(options) == Suggestion("F3", False)


def test_equal_times_are_broken_by_burden_then_identifier() -> None:
    options = [
        ServiceOption("F2", 15.0, True, burden=0.2),
        ServiceOption("F1", 15.0, True, burden=0.8),
        ServiceOption("F3", 15.0, True, burden=0.2),
    ]
    assert suggest_facility(options) == Suggestion("F2", False)
    assert suggest_facility(list(reversed(options))) == Suggestion("F2", False)


def test_no_option_qualifies() -> None:
    assert suggest_facility([]) is None
    assert suggest_facility([ServiceOption("F1", 5.0, False)]) is None


def _example(**state: bool) -> list[ServiceOption]:
    """The worked example of OQ-57: A 8 min 55 %, B 14 min 95 %, C 10 min 80 %."""
    return [
        ServiceOption("A", 8.0, state.get("a", True), coverage_burden("below_70")),
        ServiceOption("B", 14.0, state.get("b", True), coverage_burden("at_least_90")),
        ServiceOption("C", 10.0, state.get("c", True), coverage_burden("70_to_90")),
    ]


@pytest.mark.parametrize(
    ("accepted", "expected"),
    [
        (10, Suggestion("B", True)),
        (6, Suggestion("B", True)),  # B is exactly 6 minutes further
        (5, Suggestion("C", True)),
        (1, Suggestion("A", False)),
        (0, Suggestion("A", False)),
    ],
)
def test_the_worked_example_of_oq_57(accepted: int, expected: Suggestion) -> None:
    assert suggest_facility(_example(), accepted) == expected
    assert suggest_facility(_example()[::-1], accepted) == expected


def test_a_closed_facility_is_never_suggested_nor_counted_as_the_nearest() -> None:
    assert suggest_facility(_example(b=False), 10) == Suggestion("C", True)
    # A closed: the nearest is C (10 min), so 4 minutes more reach B (14 min).
    assert suggest_facility(_example(a=False), 4) == Suggestion("B", True)
    assert suggest_facility(_example(a=False), 3) == Suggestion("C", False)


def test_a_tie_of_categories_gives_the_nearest() -> None:
    same = [
        ServiceOption(f, m, True, coverage_burden("70_to_90")) for f, m in (("F1", 9), ("F2", 6))
    ]
    assert suggest_facility(same, 30) == Suggestion("F2", False)


def test_a_facility_without_a_category_is_never_preferred_for_its_burden() -> None:
    assert coverage_burden(None) == coverage_burden("below_70")
    near = ServiceOption("F1", 5.0, True, coverage_burden("below_70"))
    unknown = ServiceOption("F2", 6.0, True, coverage_burden(None))
    better = ServiceOption("F3", 7.0, True, coverage_burden("70_to_90"))
    assert suggest_facility([near, unknown], 10) == Suggestion("F1", False)
    assert suggest_facility([near, unknown, better], 10) == Suggestion("F3", True)


def test_accepted_minutes_are_compared_without_rounding_noise() -> None:
    options = [
        ServiceOption("F1", 0.1 + 0.2, True, coverage_burden("below_70")),
        ServiceOption("F2", 5.3, True, coverage_burden("at_least_90")),
    ]
    assert suggest_facility(options, 5) == Suggestion("F2", True)


def test_invalid_minutes_and_categories_are_refused() -> None:
    for bad in (-1, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="0 or more"):
            suggest_facility(_example(), bad)
    with pytest.raises(ValueError, match="not in"):
        coverage_burden("full")
