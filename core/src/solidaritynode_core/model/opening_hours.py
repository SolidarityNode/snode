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
* Days: ``Mo Tu We Th Fr Sa Su`` (also ``Mon … Sun``, and the Greek ``Δε Τρ Τε Πε Πα Σα Κυ``
  or ``Δευ Τρι Τετ Πεμ Παρ Σαβ Κυρ``; any case, with or without accents), single or as
  ascending ranges ``Mo-Fr`` / ``Δε-Πα``, separated by commas. A day may appear in only one
  rule.
* Intervals: ``HH:MM-HH:MM``, separated by commas, from ``00:00`` to ``24:00``, start before
  end, not overlapping. An en dash is read as a hyphen.
* ``off`` (or the Greek ``κλειστά``, any case, with or without accent) marks closed days.
* Days that no rule names are **closed** in the weekly pattern.

:meth:`WeeklyHours.to_text` writes the **canonical form** (two-letter English days, ranges,
``; `` between rules, closed days left out): exports and packages always use it, so
``Δευ-Παρ 08:00-16:00`` and ``Mon-Fri 08:00-16:00`` are both written ``Mo-Fr 08:00-16:00``
(the maintainer's decision of 2026-11-29, PR #14).

Out of scope (OQ-39, open): public holidays, exceptions, seasonal hours, duty rotas
(εφημερίες), and intervals past midnight.

Public API: :class:`WeeklyHours`, :class:`OpeningHoursError`, :func:`parse_opening_hours`,
:func:`canonical_opening_hours`, :data:`WEEKDAYS`, :data:`EXAMPLE`.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import pairwise
from types import MappingProxyType
from typing import Final

__all__ = [
    "EXAMPLE",
    "WEEKDAYS",
    "OpeningHoursError",
    "WeeklyHours",
    "canonical_opening_hours",
    "parse_opening_hours",
]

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
        # Greek abbreviations, folded (no accents, lower case): see _fold.
        "δε": "mo",
        "δευ": "mo",
        "τρ": "tu",
        "τρι": "tu",
        "τε": "we",
        "τετ": "we",
        "πε": "th",
        "πεμ": "th",
        "πα": "fr",
        "παρ": "fr",
        "σα": "sa",
        "σαβ": "sa",
        "κυ": "su",
        "κυρ": "su",
    }
)
_CLOSED: Final[frozenset[str]] = frozenset({"off", "κλειστα"})
"""Words for a closed day, folded."""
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

    def to_text(self) -> str:
        """Return the pattern in the canonical form of the format, ``"Mo-Fr 08:00-16:00"``.

        Days with the same intervals share one rule (consecutive days as ranges, others
        separated by commas), rules follow the order of their first day and are separated by
        ``"; "``, and closed days are left out (days not named are closed). A week closed on
        every day is ``"Mo-Su off"``. :func:`parse_opening_hours` reads it back to an equal
        pattern (OQ-39).
        """
        rules: dict[tuple[Interval, ...], list[int]] = {}
        for i, day in enumerate(WEEKDAYS):
            if self.days[day]:
                rules.setdefault(self.days[day], []).append(i)
        if not rules:
            return "Mo-Su off"
        parts = []
        for intervals, indexes in rules.items():
            runs: list[list[int]] = []
            for i in indexes:
                if runs and runs[-1][-1] == i - 1:
                    runs[-1].append(i)
                else:
                    runs.append([i])
            days = ",".join(
                _NAMES[r[0]] if len(r) == 1 else f"{_NAMES[r[0]]}-{_NAMES[r[-1]]}" for r in runs
            )
            parts.append(f"{days} {','.join(f'{s}-{e}' for s, e in intervals)}")
        return "; ".join(parts)

    def is_open_at(self, day: str, at: str) -> bool:
        """Return whether the facility is open on ``day`` at the wall-clock time ``at``.

        An interval is open at its start and closed at its end: ``08:00-16:00`` is open at
        ``08:00`` and ``15:59``, closed at ``16:00`` (ADR 0025, finding a service).

        Args:
            day: A :data:`WEEKDAYS` key.
            at: Local time as ``"HH:MM"``.

        Returns:
            ``True`` when ``at`` is inside an interval of ``day``.

        Raises:
            ValueError: If ``at`` is not ``HH:MM``.
        """
        minute = _minutes(_time(at, at))
        return any(_minutes(s) <= minute < _minutes(e) for s, e in self.days[day])

    def covers(self, other: WeeklyHours) -> bool:
        """Return whether every opening minute of ``other`` lies within this pattern (OQ-39).

        A service is open only while its facility is, so the hours of a facility cover those of
        each of its services. Intervals that touch count as one: ``08:00-12:00,12:00-16:00``
        covers ``08:00-16:00``.

        Args:
            other: The weekly pattern to look for in this one, for example of a service.

        Returns:
            ``True`` when no day of ``other`` has a minute outside this pattern.
        """
        return all(self._open_minutes(d) >= other._open_minutes(d) for d in WEEKDAYS)

    def _open_minutes(self, day: str) -> set[int]:
        return {m for s, e in self.days[day] for m in range(_minutes(s), _minutes(e))}

    def minutes_open(self, day: str) -> int:
        """Return how many minutes the facility is open on ``day`` (a :data:`WEEKDAYS` key)."""
        return sum(_minutes(e) - _minutes(s) for s, e in self.days[day])


_NAMES: Final[tuple[str, ...]] = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")


def _fold(value: str) -> str:
    """Lower case without accents, so ``Δευ``, ``ΔΕΥ`` and ``Δεύ`` read the same."""
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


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
        ends = [_fold(e.strip()) for e in item.split("-")]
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
            [] if _fold(spec) in _CLOSED else [_interval(i) for i in re.split(r"\s*,\s*", spec)]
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


def canonical_opening_hours(text: str | None) -> str | None:
    """Return opening hours in the canonical form, or the text as it is if it cannot be read.

    Args:
        text: Opening hours as written in a file or a form (OQ-39 format), or ``None``.

    Returns:
        ``WeeklyHours.to_text()`` of the parsed text (for example ``"Δευ-Παρ 08:00-16:00"``
        becomes ``"Mo-Fr 08:00-16:00"``); the stripped text unchanged when it does not follow
        the format (the import reports it as a warning); ``None`` for no text.
    """
    if text is None or not text.strip():
        return None
    try:
        return parse_opening_hours(text).to_text()
    except OpeningHoursError:
        return text.strip()
