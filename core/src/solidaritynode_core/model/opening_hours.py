"""Weekly opening hours of a facility, parsed from the import template's text (OQ-39).

The hourly model of Paper 4 needs to know when each facility is open (OQ-39, "facility
calendars"). The maintainer decided (2026-11-29, PR #14) that the template's free text becomes
a **documented, validated format** parsed into a **weekly pattern**: for each weekday, the time
intervals when the facility is open. The original text is kept for display.

Format (a subset of the OpenStreetMap ``opening_hours`` syntax)::

    Mo-Fr 08:00-16:00; Sa 09:00-13:00
    Mo,We 08:00-12:00,17:00-20:00; Fr 08:00-14:00
    Mo-Su 00:00-24:00
    Mo-Fr 08:00-16:00; Sa-Su off

* Rules are separated by ``;`` (the Greek question mark U+037E, which Greek keyboards type
  for it, is read the same). Each rule is ``<days> <intervals>`` or ``<days> off``.
* Days: ``Mo Tu We Th Fr Sa Su`` (also ``Mon … Sun``; any case), single or as ascending ranges
  ``Mo-Fr``, separated by commas. A day may appear in only one rule.
* Intervals: ``HH:MM-HH:MM``, separated by commas, from ``00:00`` to ``24:00``, start before
  end, not overlapping. An en dash is read as a hyphen.
* Days that no rule names are **closed** in the weekly pattern.

Out of scope (OQ-39, open): public holidays, exceptions, seasonal hours, duty rotas
(εφημερίες), and intervals past midnight.

Public API: :class:`WeeklyHours`, :class:`OpeningHoursError`, :func:`parse_opening_hours`,
:data:`WEEKDAYS`, :data:`EXAMPLE`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import pairwise
from types import MappingProxyType
from typing import Final

__all__ = ["EXAMPLE", "WEEKDAYS", "OpeningHoursError", "WeeklyHours", "parse_opening_hours"]

WEEKDAYS: Final[tuple[str, ...]] = ("mo", "tu", "we", "th", "fr", "sa", "su")
"""Weekday keys of a weekly pattern, Monday first (ISO 8601)."""

EXAMPLE: Final[str] = "Mo-Fr 08:00-16:00; Sa 09:00-13:00"
"""An example of the format, quoted in the template instructions and the validation report."""

_ALIASES: Final[Mapping[str, str]] = MappingProxyType(
    {
        **{d: d for d in WEEKDAYS},
        "mon": "mo",
        "tue": "tu",
        "wed": "we",
        "thu": "th",
        "fri": "fr",
        "sat": "sa",
        "sun": "su",
    }
)
_TIME = re.compile(r"^([01]\d|2[0-4]):([0-5]\d)$")


class OpeningHoursError(ValueError):
    """A text that does not follow the format; ``part`` is the piece that could not be read."""

    def __init__(self, part: str) -> None:
        """Keep the unreadable piece (shown to the user in the validation report)."""
        super().__init__(f"cannot read {part!r}")
        self.part = part


Interval = tuple[str, str]
"""An opening interval ``(start, end)`` as ``"HH:MM"`` strings, end after start."""


@dataclass(frozen=True, slots=True)
class WeeklyHours:
    """The weekly opening pattern of a facility (OQ-39: weekly pattern only).

    Attributes:
        days: For each weekday key of :data:`WEEKDAYS`, the open intervals in time order (an
            empty tuple: closed that day). Times are local wall-clock ``"HH:MM"``.
    """

    days: Mapping[str, tuple[Interval, ...]]

    def __post_init__(self) -> None:
        """Check the keys and freeze the mapping."""
        if set(self.days) != set(WEEKDAYS):
            raise ValueError(f"a weekly pattern has exactly the keys {', '.join(WEEKDAYS)}")
        object.__setattr__(
            self, "days", MappingProxyType({d: tuple(self.days[d]) for d in WEEKDAYS})
        )

    def to_json(self) -> str:
        """Return the pattern as compact JSON, ``{"mo": [["08:00", "16:00"]], …}``.

        This is the ``operating_hours_pattern`` column of the facilities layer of a package.
        """
        return json.dumps(
            {d: [list(i) for i in self.days[d]] for d in WEEKDAYS}, separators=(",", ":")
        )

    @classmethod
    def from_json(cls, value: str) -> WeeklyHours:
        """Read a pattern written by :meth:`to_json`.

        Raises:
            ValueError: If it is not such a pattern.
        """
        data = json.loads(value)
        if not isinstance(data, dict):
            raise ValueError("a weekly pattern is a JSON object")
        days: dict[str, tuple[Interval, ...]] = {}
        for d in WEEKDAYS:
            raw = data.get(d)
            if not isinstance(raw, list):
                raise ValueError(f"weekly pattern: {d} must be a list of intervals")
            days[d] = tuple(_interval(f"{i[0]}-{i[1]}") for i in raw)
        return cls(days)

    def minutes_open(self, day: str) -> int:
        """Return how many minutes the facility is open on ``day`` (a :data:`WEEKDAYS` key)."""
        return sum(_minutes(e) - _minutes(s) for s, e in self.days[day])


def _minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def _time(value: str, part: str) -> str:
    match = _TIME.match(value.strip())
    if not match or (match.group(1) == "24" and match.group(2) != "00"):
        raise OpeningHoursError(part)
    return f"{match.group(1)}:{match.group(2)}"


def _interval(text: str) -> Interval:
    pieces = text.split("-")
    if len(pieces) != 2:
        raise OpeningHoursError(text)
    start, end = _time(pieces[0], text), _time(pieces[1], text)
    if _minutes(start) >= _minutes(end):
        raise OpeningHoursError(text)
    return (start, end)


def _days(text: str) -> list[str]:
    found: list[str] = []
    for item in text.split(","):
        item = item.strip()
        ends = [e.strip().lower() for e in item.split("-")]
        if not 1 <= len(ends) <= 2 or any(e not in _ALIASES for e in ends):
            raise OpeningHoursError(item)
        first, last = WEEKDAYS.index(_ALIASES[ends[0]]), WEEKDAYS.index(_ALIASES[ends[-1]])
        if last < first:
            raise OpeningHoursError(item)
        found.extend(WEEKDAYS[first : last + 1])
    return found


def parse_opening_hours(text: str) -> WeeklyHours:
    """Parse opening hours written in the template's format into a weekly pattern (OQ-39).

    Args:
        text: For example ``"Mo-Fr 08:00-16:00; Sa 09:00-13:00"`` (see the module docstring).

    Returns:
        The weekly pattern; days no rule names are closed.

    Raises:
        OpeningHoursError: If the text does not follow the format; its ``part`` is the piece
            that could not be read (an unknown day, a bad time, a day named twice, overlapping
            intervals, or an empty text).
    """
    cleaned = text.replace("–", "-").replace("—", "-").replace(";", ";").strip()
    if not cleaned:
        raise OpeningHoursError(text)
    days: dict[str, list[Interval]] = {}
    for rule in (r.strip() for r in cleaned.split(";")):
        if not rule:
            continue
        match = re.match(r"^(\S+)\s+(.+)$", rule)
        if not match:
            raise OpeningHoursError(rule)
        names = _days(match.group(1))
        spec = match.group(2).strip()
        intervals: list[Interval] = (
            [] if spec.lower() == "off" else [_interval(i) for i in re.split(r"\s*,\s*", spec)]
        )
        intervals.sort(key=lambda i: _minutes(i[0]))
        for a, b in pairwise(intervals):
            if _minutes(b[0]) < _minutes(a[1]):
                raise OpeningHoursError(f"{a[0]}-{a[1]},{b[0]}-{b[1]}")
        for day in names:
            if day in days:
                raise OpeningHoursError(match.group(1))
            days[day] = intervals
    if not days:
        raise OpeningHoursError(text)
    return WeeklyHours({d: tuple(days.get(d, [])) for d in WEEKDAYS})
