"""Direction of network edges read from a source (ADR 0024; DP-003).

An edge is drawn from ``from_node`` to ``to_node``. The package stores the time per mode in each
direction: ``travel_time_<mode>_min`` (from → to) and ``travel_time_<mode>_tf_min`` (to → from,
empty = not passable). A source gives the direction in one of these ways, checked in this order
for each mode:

1. **Times per direction**: a ``travel_time_<mode>_tf_min`` column (the package's own form).
2. **A direction field per mode**: ``oneway_<mode>`` (for example ``oneway_car``,
   ``oneway_walk``), as from OSM ``oneway:foot`` or a QGIS direction field per mode.
3. **A general direction field**, for cars only: ``oneway`` (OSM), ``dir_travel`` (ArcGIS) or
   ``direction`` (INSPIRE). Pedestrians are not bound by it, as in OSM.

Recognised values (case does not matter): forward ``yes``, ``true``, ``1``, ``FT``, ``F``,
``inDirection``, ``forward``; backward ``-1``, ``reverse``, ``TF``, ``T``,
``inOppositeDirection``, ``backward``; both ``no``, ``false``, ``0``, ``B``, ``bothDirections``,
``both`` or empty. Any other value is reported and taken as both directions. Without any of
these, an edge has the same time both ways.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

__all__ = ["MODES", "EdgeDirection", "direction_columns", "edge_direction"]

MODES = ("walk", "car")
Direction = Literal["forward", "backward", "both"]

_VALUES: dict[str, Direction] = {
    **dict.fromkeys(("yes", "true", "1", "ft", "f", "indirection", "forward"), "forward"),
    **dict.fromkeys(("-1", "reverse", "tf", "t", "inoppositedirection", "backward"), "backward"),
    **dict.fromkeys(("no", "false", "0", "b", "bothdirections", "both", ""), "both"),
}
_GENERAL_FIELDS = ("oneway", "dir_travel", "direction")


def direction_columns(columns: Iterable[str]) -> list[str]:
    """Return the columns of a source edge table that carry direction (empty: none)."""
    names = {c.lower() for c in columns}
    wanted = [f"travel_time_{m}_tf_min" for m in MODES]
    wanted += [f"oneway_{m}" for m in MODES]
    wanted += list(_GENERAL_FIELDS)
    return [c for c in wanted if c in names]


@dataclass
class EdgeDirection:
    """Times per direction of one edge, and what could not be read."""

    times: dict[str, tuple[float | None, float | None]] = field(default_factory=dict)
    """Mode → (minutes from → to, minutes to → from); ``None``: not passable that way."""
    unknown: list[tuple[str, str]] = field(default_factory=list)
    """(column, value) of direction values that were not recognised."""


def _number(value: object) -> float | None:
    if value is None or value == "":
        return None
    return float(str(value))


def edge_direction(attrs: Mapping[str, Any]) -> EdgeDirection:
    """Return the times of one source edge per mode and direction (see the module docstring).

    Args:
        attrs: The edge's attributes, with lower-case column names.
    """
    out = EdgeDirection()
    for mode in MODES:
        there = _number(attrs.get(f"travel_time_{mode}_min"))
        back_column = f"travel_time_{mode}_tf_min"
        if back_column in attrs:
            out.times[mode] = (there, _number(attrs[back_column]))
            continue
        fields = [f"oneway_{mode}"] + (list(_GENERAL_FIELDS) if mode == "car" else [])
        column = next((c for c in fields if c in attrs and attrs[c] is not None), None)
        if column is None:
            out.times[mode] = (there, there)
            continue
        raw = str(attrs[column]).strip()
        direction = _VALUES.get(raw.lower())
        if direction is None:
            out.unknown.append((column, raw))
            direction = "both"
        if direction == "forward":
            out.times[mode] = (there, None)
        elif direction == "backward":
            out.times[mode] = (None, there)
        else:
            out.times[mode] = (there, there)
    return out
