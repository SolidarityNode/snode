"""Finding a service: the opening interval and the suggested facility (ADR 0025, #239)."""

from __future__ import annotations

import pytest

from solidaritynode_core.accessibility import ServiceOption, suggest_facility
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
    assert suggest_facility(options) == "F2"


def test_a_facility_without_hours_is_not_excluded_and_an_unreachable_one_never_suggested() -> None:
    options = [
        ServiceOption("F1", None, True),
        ServiceOption("F2", float("inf"), None),
        ServiceOption("F3", 40.0, None),
    ]
    assert suggest_facility(options) == "F3"


def test_equal_times_are_broken_by_burden_then_identifier() -> None:
    options = [
        ServiceOption("F2", 15.0, True, burden=0.2),
        ServiceOption("F1", 15.0, True, burden=0.8),
        ServiceOption("F3", 15.0, True, burden=0.2),
    ]
    assert suggest_facility(options) == "F2"
    assert suggest_facility(list(reversed(options))) == "F2"


def test_no_option_qualifies() -> None:
    assert suggest_facility([]) is None
    assert suggest_facility([ServiceOption("F1", 5.0, False)]) is None
