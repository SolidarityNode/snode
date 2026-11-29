"""Opening hours: the template's format parsed into a weekly pattern (OQ-39)."""

from __future__ import annotations

import pytest

from solidaritynode_core.model import OpeningHoursError, WeeklyHours, parse_opening_hours
from solidaritynode_core.model.opening_hours import EXAMPLE, WEEKDAYS


def test_example_of_the_template() -> None:
    hours = parse_opening_hours(EXAMPLE)
    assert hours.days["mo"] == (("08:00", "16:00"),)
    assert hours.days["fr"] == (("08:00", "16:00"),)
    assert hours.days["sa"] == (("09:00", "13:00"),)
    assert hours.days["su"] == ()  # not named: closed
    assert hours.minutes_open("mo") == 480
    assert hours.minutes_open("su") == 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mon-Fri 08:00-16:00", {"mo": [("08:00", "16:00")], "sa": []}),  # the demo data
        ("mo,we 08:00-12:00, 17:00-20:00", {"mo": [("08:00", "12:00"), ("17:00", "20:00")]}),
        ("Mo-Su 00:00-24:00", {"su": [("00:00", "24:00")]}),
        ("Mo-Fr 08:00–16:00; Sa-Su off", {"fr": [("08:00", "16:00")], "sa": [], "su": []}),
        ("Tu 17:00-20:00,08:00-12:00", {"tu": [("08:00", "12:00"), ("17:00", "20:00")]}),
        ("  Mo 08:00-16:00 ;  ", {"mo": [("08:00", "16:00")], "tu": []}),
        ("Mo 08:00-16:00; Tu 09:00-12:00", {"tu": [("09:00", "12:00")]}),
    ],
)
def test_parse(text: str, expected: dict[str, list[tuple[str, str]]]) -> None:
    hours = parse_opening_hours(text)
    for day, intervals in expected.items():
        assert list(hours.days[day]) == intervals


@pytest.mark.parametrize(
    ("text", "part"),
    [
        ("Mon to Fri 8-4", "to Fri 8-4"),
        ("Mo-Fr 8:00-16:00", "8:00-16:00"),
        ("Mo-Fr 08:00-16:60", "08:00-16:60"),
        ("Mo-Fr 16:00-08:00", "16:00-08:00"),
        ("Mo-Fr 08:00-25:00", "08:00-25:00"),
        ("Mo-Fr 08:00-24:30", "08:00-24:30"),
        ("Fr-Mo 08:00-16:00", "Fr-Mo"),
        ("Xx 08:00-16:00", "Xx"),
        ("Mo-Fr 08:00-16:00; Fr 17:00-19:00", "Fr"),
        ("Mo 08:00-12:00,11:00-14:00", "08:00-12:00,11:00-14:00"),
        ("Mo-Fr", "Mo-Fr"),
        ("", ""),
        ("κατόπιν ραντεβού", "κατόπιν"),
    ],
)
def test_reject(text: str, part: str) -> None:
    with pytest.raises(OpeningHoursError) as info:
        parse_opening_hours(text)
    assert info.value.part == part


def test_json_round_trip() -> None:
    hours = parse_opening_hours("Mo-Fr 08:00-12:00,17:00-20:00; Sa 09:00-13:00")
    text = hours.to_json()
    assert text.startswith('{"mo":[["08:00","12:00"],["17:00","20:00"]]')
    assert WeeklyHours.from_json(text) == hours
    with pytest.raises(ValueError, match="keys"):
        WeeklyHours({"mo": ()})
    with pytest.raises(ValueError, match="list"):
        WeeklyHours.from_json('{"mo": "08:00-16:00"}')
    assert len(WEEKDAYS) == 7
