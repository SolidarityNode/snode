"""Origins of the spatial units in the hub (Spec 01 R13a; OQ-51; ADR 0013; DP-003 step 6a).

An **origin** is a place where residents of a spatial unit live: a network node with the share of
the unit's residents who live there. Origins are prepared outside the platform (OQ-51, decision 5)
and registered as a source of the layer type ``origins``, in the columns of the package layer:
``origin_id``, ``unit_id`` (the spatial unit's id in the hub), ``node_id``, ``population_share`` and
optionally ``name``. The hub checks them and stores them as they are: it computes no share and
chooses no node.

A package holds origins for all its spatial units or for none (OQ-51, decision 6).
:func:`read_origins` checks the rows of a base step, :func:`package_origin_checks` the features of a
package before it is published. Both are free of the database.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from solidaritynode_backend.services.hub.common import Check, check
from solidaritynode_backend.services.packages import ORIGIN_SHARE_TOLERANCE

__all__ = [
    "OriginRow",
    "origin_label",
    "package_origin_checks",
    "read_origins",
    "with_origins",
]


_UNITS_NAMED = 20
"""Units named in the warning of a base step, whose area may be wide; the rest are counted."""


@dataclass(frozen=True, slots=True)
class OriginRow:
    """One origin of a spatial unit, as the source gives it."""

    id: str
    unit: str
    node: str
    share: float
    """Share of the unit's residents, in (0, 1]."""
    name: str | None
    wkb: bytes
    """Position, in the CRS of the source."""


def origin_label(unit: str, origin: str) -> str:
    """Name an origin in a report, after its spatial unit."""
    return f"{unit}/{origin}"


def with_origins(
    units: Mapping[str, str], origins: Mapping[str, tuple[str, str]]
) -> dict[str, str]:
    """Return the nodes to check for connectivity: of the units and of their other origins.

    Args:
        units: Spatial unit → its network node.
        origins: Origin id → (its spatial unit, its network node). An origin on its unit's own
            node needs no check of its own.
    """
    out = dict(units)
    for origin, (unit, node) in origins.items():
        if units.get(unit) != node:
            out[origin_label(unit, origin)] = node
    return out


def _text(value: object) -> str:
    return str(value if value is not None else "").strip()


def _share(value: object) -> float | None:
    """The population share, or ``None`` when it is not a number in (0, 1]."""
    try:
        share = float(str(value))
    except ValueError:
        return None
    return share if math.isfinite(share) and 0.0 < share <= 1.0 else None


def _off_one(shares: Iterable[float]) -> float | None:
    """The sum of the shares of a unit when it is not 1, else ``None``."""
    total = math.fsum(shares)
    return total if abs(total - 1.0) > ORIGIN_SHARE_TOLERANCE else None


def read_origins(
    rows: Iterable[tuple[Mapping[str, Any], bytes | None]],
    units: Iterable[str],
    split: Mapping[str, Sequence[str]],
) -> tuple[list[OriginRow], list[Check]]:
    """Check the rows of an origins source for the spatial units of a base step.

    Rows of other units are skipped, except that an ``origin_id`` must be unique in the whole
    source. A unit that the base step split at a municipal boundary (OQ-58) needs origins for
    each part: rows that name the whole unit are left out with a warning, because their shares
    are of the whole unit.

    Args:
        rows: Attributes and position (WKB) of every row of the source.
        units: Hub ids of the spatial units of the area.
        split: Parts of each unit that was split, by the id of the whole unit.

    Returns:
        The origins of the area, in the order of their ids, and what the checks found: errors
        for values that cannot be used, warnings for units without an origin.
    """
    wanted = set(units)
    checks: list[Check] = []
    found: dict[str, OriginRow] = {}
    named: set[str] = set()
    ids: Counter[str] = Counter()
    of_split: set[str] = set()
    not_usable: set[str] = set()
    for attrs, wkb in rows:
        origin, unit = _text(attrs.get("origin_id")), _text(attrs.get("unit_id"))
        if origin:
            ids[origin] += 1
        if unit in split:
            of_split.add(unit)
            continue
        if unit not in wanted:
            continue
        named.add(unit)
        node, share = _text(attrs.get("node_id")), _share(attrs.get("population_share"))
        if not origin or wkb is None:
            checks.append(check("hub.base.origin_incomplete", "error", unit=unit))
            not_usable.add(unit)
        elif share is None:
            checks.append(
                check(
                    "hub.base.origin_share_value",
                    "error",
                    id=origin,
                    unit=unit,
                    value=attrs.get("population_share"),
                )
            )
            not_usable.add(unit)
        else:
            name = _text(attrs.get("name")) or None
            found[origin] = OriginRow(origin, unit, node, share, name, wkb)
    for origin in sorted(o for o in found if ids[o] > 1):
        checks.append(
            check("hub.base.duplicate_code", "error", layer="origins", id=origin, count=ids[origin])
        )
        not_usable.add(found[origin].unit)
    by_unit: dict[str, list[float]] = defaultdict(list)
    for row in found.values():
        by_unit[row.unit].append(row.share)
    for unit in sorted(set(by_unit) - not_usable):
        if (total := _off_one(by_unit[unit])) is not None:
            checks.append(check("hub.base.origin_shares", "error", unit=unit, total=f"{total:.6g}"))
    for unit in sorted(of_split):
        checks.append(
            check("hub.base.origin_unit_split", "warning", id=unit, parts=", ".join(split[unit]))
        )
    without = sorted(wanted - named)
    if named and without:
        units_named = ", ".join(without[:_UNITS_NAMED])
        if len(without) > _UNITS_NAMED:
            units_named += ", …"
        checks.append(
            check("hub.base.origins_missing", "warning", count=len(without), units=units_named)
        )
    elif without:
        checks.append(check("hub.base.no_origins", "info"))
    return [found[o] for o in sorted(found)], checks


def package_origin_checks(
    features: Mapping[str, Sequence[Mapping[str, Any]]], on: date
) -> list[Check]:
    """Say why the origins of a package would be refused, if they would (OQ-51, decision 6).

    The same conditions as the installation's import, on the features open on ``on``: every
    spatial unit has an origin, the shares of a unit sum to 1, and every node is in the package.

    Args:
        features: The rows of the package per layer (``feature_id``, ``valid_to``,
            ``properties``).
        on: The date of the package.

    Returns:
        Errors; none when the package holds no open origin.
    """

    def open_rows(layer: str) -> list[Mapping[str, Any]]:
        return [f for f in features.get(layer, ()) if f["valid_to"] is None or f["valid_to"] > on]

    origins = open_rows("origins")
    if not origins:
        return []
    shares: dict[str, list[float]] = defaultdict(list)
    for f in origins:
        shares[str(f["properties"]["unit_id"])].append(float(f["properties"]["population_share"]))
    units = {str(u["feature_id"]) for u in open_rows("spatial_units")}
    nodes = {str(n["feature_id"]) for n in open_rows("network_nodes")}
    checks: list[Check] = []
    if without := sorted(units - set(shares)):
        checks.append(
            check(
                "hub.publish.origins_missing",
                "error",
                count=len(without),
                units=", ".join(without),
            )
        )
    if off := sorted(u for u in units & set(shares) if _off_one(shares[u]) is not None):
        checks.append(check("hub.publish.origin_shares", "error", units=", ".join(off)))
    if far := sorted(
        str(f["feature_id"]) for f in origins if str(f["properties"]["node_id"]) not in nodes
    ):
        checks.append(check("hub.publish.origin_nodes", "error", origins=", ".join(far)))
    return checks
