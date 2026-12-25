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


@pytest.mark.parametrize(
    ("text", "canonical"),
    [
        # Greek abbreviations (two or three letters), any case, with or without accents.
        ("Δε-Πα 08:00-16:00", "Mo-Fr 08:00-16:00"),
        ("Δευ-Παρ 08:00-16:00; Σαβ 09:00-13:00", "Mo-Fr 08:00-16:00; Sa 09:00-13:00"),
        ("ΔΕΥ-ΠΑΡ 08:00-16:00", "Mo-Fr 08:00-16:00"),
        ("Δεύ,Τετ 08:00-12:00", "Mo,We 08:00-12:00"),
        ("Τρ 08:00-12:00; Τε 08:00-12:00; Πε 08:00-12:00", "Tu-Th 08:00-12:00"),
        ("Πέμ-Κυρ 10:00-14:00", "Th-Su 10:00-14:00"),
        ("Σα-Κυ 10:00-14:00", "Sa-Su 10:00-14:00"),
        # «κλειστά» as off, any case, with or without accent.
        ("Δε-Πα 08:00-16:00; Σα-Κυ κλειστά", "Mo-Fr 08:00-16:00"),
        ("Mo-Fr 08:00-16:00; Sa ΚΛΕΙΣΤΑ", "Mo-Fr 08:00-16:00"),
        ("Mo-Su κλειστα", "Mo-Su off"),
        # English forms are written canonically too.
        ("Mon-Fri 08:00-16:00", "Mo-Fr 08:00-16:00"),
        ("mo,we,fr 08:00-12:00, 17:00-20:00", "Mo,We,Fr 08:00-12:00,17:00-20:00"),
        ("Sa 09:00-13:00; Mo-Fr 08:00–16:00", "Mo-Fr 08:00-16:00; Sa 09:00-13:00"),
        ("Mo-Tu 08:00-16:00; Th-Fr 08:00-16:00", "Mo-Tu,Th-Fr 08:00-16:00"),
    ],
)
def test_greek_days_and_canonical_form(text: str, canonical: str) -> None:
    from solidaritynode_core.model import canonical_opening_hours

    hours = parse_opening_hours(text)
    assert hours.to_text() == canonical
    assert parse_opening_hours(canonical) == hours  # the canonical form reads back the same
    assert canonical_opening_hours(text) == canonical


@pytest.mark.parametrize(
    ("text", "part"),
    [
        ("Δευτέρα-Παρασκευή 08:00-16:00", "Δευτέρα-Παρασκευή"),  # full names are not accepted
        ("Πα-Δε 08:00-16:00", "Πα-Δε"),  # ranges ascend
        ("Δε-Πα 08:00-16:00; Mo 17:00-19:00", "Mo"),  # Monday named twice
        ("Δε-Πα κλειστό", "κλειστό"),  # only «κλειστά» means closed
    ],
)
def test_reject_greek(text: str, part: str) -> None:
    with pytest.raises(OpeningHoursError) as info:
        parse_opening_hours(text)
    assert info.value.part == part


def test_canonical_keeps_unreadable_text() -> None:
    from solidaritynode_core.model import canonical_opening_hours

    assert canonical_opening_hours("κατόπιν ραντεβού ") == "κατόπιν ραντεβού"
    assert canonical_opening_hours("  ") is None
    assert canonical_opening_hours(None) is None


@pytest.mark.parametrize(
    ("facility", "service", "expected"),
    [
        ("Mo-Fr 08:00-20:00", "Mo-Fr 08:00-20:00", True),
        ("Mo-Fr 08:00-20:00; Sa 09:00-13:00", "Mo-Fr 08:00-16:00", True),
        ("Mo-Fr 08:00-12:00,12:00-16:00", "Mo 08:00-16:00", True),  # intervals that touch
        ("Mo-Fr 08:00-20:00", "Mo-Su off", True),
        ("Mo-Fr 08:00-16:00", "Mo-Fr 08:00-16:01", False),
        ("Mo-Fr 08:00-16:00", "Mo-Fr 07:59-16:00", False),
        ("Mo-Fr 08:00-16:00", "Sa 09:00-13:00", False),  # a day the facility is closed
        ("Mo-Fr 08:00-12:00,17:00-20:00", "Mo 08:00-20:00", False),  # the break
    ],
)
def test_facility_hours_cover_the_hours_of_a_service(
    facility: str, service: str, expected: bool
) -> None:
    """A service is open only while its facility is (#278)."""
    assert parse_opening_hours(facility).covers(parse_opening_hours(service)) is expected
