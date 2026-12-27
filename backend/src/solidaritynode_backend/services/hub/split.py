"""Spatial units that a municipal boundary crosses (Spec 01 §6; OQ-58; DP-003 step 3a).

The spatial unit of the first application is the postal code (ΤΚ), whose area follows mail
delivery and may lie in two municipalities. **Settlements decide, not area**:

* a boundary that crosses only uninhabited land leaves the unit whole, in the municipality of
  its settlements;
* a unit with residents in more than one municipality is split at the boundary into one unit per
  municipality, each with the settlements on its side;
* a settlement cut by the boundary gives each part its own residents: from the building blocks
  where the population source has them, otherwise by the settlement's residential area on each
  side. A population known only for the whole unit is shared among its residential parts by
  their area (OQ-51, decision 5).

:func:`share_residents` holds the rule and has no database; :func:`split_units` applies it to the
temporary tables of the base step (:mod:`.base`).
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

from solidaritynode_backend.services.hub.common import Check, check

__all__ = [
    "MIN_AREA_M2",
    "WHOLE",
    "PlaceRows",
    "Shares",
    "SplitResult",
    "groups_above",
    "part_name",
    "set_aside_crossing",
    "share_count",
    "share_residents",
    "split_units",
    "total",
]

MIN_AREA_M2 = 1.0
"""Overlaps up to this area come from the precision of the coordinates and are ignored (m²)."""

type Place = tuple[str, str]
"""``(settlement code, building block code)`` of a population row; ``""`` where not given."""
type PlaceRows = dict[Place, dict[str, int]]
"""Residents per place and group of one spatial unit, as the population source has them."""

WHOLE: Place = ("", "")
"""Place of a population row given for the whole spatial unit."""


@dataclass(frozen=True)
class Shares:
    """How the residents of one spatial unit fall into municipalities."""

    population: dict[str, dict[str, int]]
    """Residents per municipality and group; only the municipalities with residents."""
    by_block: tuple[str, ...] = ()
    """Settlements cut by the boundary whose residents came from their building blocks."""
    by_area: Mapping[str, dict[str, float]] = field(default_factory=dict)
    """Share of the residential area per municipality of each settlement shared by area."""
    whole_by_area: Mapping[str, float] = field(default_factory=dict)
    """The same for the whole unit, when its population is not known per settlement."""


def share_count(count: int, weights: Mapping[str, float]) -> dict[str, int]:
    """Share a count of people in proportion to ``weights``, as whole people that sum to it.

    Each side gets the whole part of its share; the people left over go to the largest
    remainders (equal remainders: by the order of the keys).

    Args:
        count: Number of people.
        weights: Weight per side (residential area in m²), at least one positive.

    Returns:
        People per side.
    """
    total = sum(weights.values())
    # Rounded, so that the noise of the coordinates does not decide between equal remainders.
    exact = {k: round(count * w / total, 6) for k, w in weights.items()}
    out = {k: math.floor(v) for k, v in exact.items()}
    for k in sorted(exact, key=lambda k: (out[k] - exact[k], k))[: count - sum(out.values())]:
        out[k] += 1
    return out


def _fractions(areas: Mapping[str, float]) -> dict[str, float]:
    total = sum(areas.values())
    return {m: a / total for m, a in sorted(areas.items())}


def share_residents(
    rows: PlaceRows,
    areas: Mapping[str, Mapping[str, float]],
    block_side: Mapping[Place, str],
) -> Shares:
    """Share the residents of a spatial unit among the municipalities it lies in (OQ-58).

    Args:
        rows: The unit's population rows per place.
        areas: Residential area of the unit per settlement and municipality, in m²; every
            settlement of ``rows`` is in it.
        block_side: Municipality of each building block of ``rows``.

    Returns:
        The residents per municipality. More than one municipality: the unit is split. Without
        any resident in ``rows`` the residential area decides: every municipality that has some
        when the population is not known, the one with most of it when the source says zero.
    """
    unit_area: dict[str, float] = defaultdict(float)
    for by_mun in areas.values():
        for mun, area in by_mun.items():
            unit_area[mun] += area
    groups = sorted({g for values in rows.values() for g in values})
    people: dict[str, dict[str, int]] = {}

    def add(mun: str, group: str, count: int) -> None:
        people.setdefault(mun, dict.fromkeys(groups, 0))[group] += count

    by_block: set[str] = set()
    by_area: dict[str, dict[str, float]] = {}
    whole: dict[str, float] = {}
    for (settlement, block), values in sorted(rows.items()):
        if block:
            sides: Mapping[str, float] = {block_side[settlement, block]: 1.0}
            if len(areas.get(settlement, {})) > 1:
                by_block.add(settlement)
        elif settlement:
            sides = areas[settlement]
            if len(sides) > 1:
                by_area[settlement] = _fractions(sides)
        else:
            sides = unit_area
            if len(sides) > 1:
                whole = _fractions(sides)
        for group, count in values.items():
            for mun, n in share_count(count, sides).items():
                add(mun, group, n)
    inhabited = {m: v for m, v in sorted(people.items()) if sum(v.values())}
    if not inhabited:
        most = min(unit_area, key=lambda m: (-unit_area[m], m))
        muns = [most] if rows else sorted(unit_area)
        inhabited = {m: dict.fromkeys(groups, 0) for m in muns}
    return Shares(inhabited, tuple(sorted(by_block)), by_area, whole)


_GREEK = re.compile(r"[\u0370-\u03ff]")


def part_name(unit: str, municipality: str) -> str:
    """Name a part of a split unit after the unit and its municipality (OQ-58, decision 2).

    In the language of the municipality's name in the source: "ΤΚ 15125, τμήμα του δήμου Χ" or
    "Postal code 15125, part of Municipality X".
    """
    if _GREEK.search(municipality):
        return f"{unit}, τμήμα του δήμου {municipality.removeprefix('Δήμος ')}"
    return f"{unit}, part of {municipality}"


# --- In the temporary tables of the base step ----------------------------------------------


def set_aside_crossing(db: Session, selected: Sequence[str]) -> int:
    """Move the units that a municipal boundary crosses from ``hb_unit`` to ``hb_cross``.

    ``hb_mun`` must hold every municipality the units of ``hb_unit`` touch. A unit is moved when
    it has land in more than one municipality and at least one of them is in ``selected``. The
    municipalities must be valid; an invalid unit is compared as ``ST_MakeValid`` repairs it
    and moved as it is, so that the step can name it.

    Returns:
        How many units were moved.
    """
    for sql in (
        "CREATE INDEX ON hb_mun USING gist (geom)",
        "CREATE TEMP TABLE hb_cross ON COMMIT DROP AS "
        "SELECT coalesce(u.code, u.key) AS id, u.* FROM hb_unit u WHERE FALSE",
        "CREATE TEMP TABLE hb_side ON COMMIT DROP AS "
        "SELECT coalesce(u.code, u.key) AS id, m.code AS mun, "
        "sum(ST_Area(ST_Intersection(u.geom, m.geom))) AS area "
        "FROM (SELECT code, key, CASE WHEN ST_IsValid(geom) THEN geom "
        "ELSE ST_CollectionExtract(ST_MakeValid(geom), 3) END AS geom FROM hb_unit) u "
        "JOIN hb_mun m ON ST_Intersects(u.geom, m.geom) "
        "WHERE NOT EXISTS (SELECT 1 FROM hb_mun c WHERE ST_Covers(c.geom, u.geom)) GROUP BY 1, 2",
    ):
        db.execute(text(sql))
    db.execute(text("DELETE FROM hb_side WHERE area <= :a"), {"a": MIN_AREA_M2})
    db.execute(
        text(
            "INSERT INTO hb_cross SELECT coalesce(u.code, u.key), u.* FROM hb_unit u "
            "WHERE coalesce(u.code, u.key) IN (SELECT id FROM hb_side GROUP BY id "
            "HAVING count(*) > 1 AND bool_or(mun = ANY(:sel)))"
        ),
        {"sel": list(selected)},
    )
    db.execute(text("DELETE FROM hb_unit WHERE coalesce(code, key) IN (SELECT id FROM hb_cross)"))
    return int(db.execute(text("SELECT count(*) FROM hb_cross")).scalar_one())


@dataclass
class SplitResult:
    """What :func:`split_units` did, by the id (code, or geometry key) of the source unit."""

    parts: dict[str, list[str]] = field(default_factory=dict)
    """Ids of the parts of each unit that was split."""
    population: dict[str, dict[str, int]] = field(default_factory=dict)
    """Residents per group of every part and of every unit kept whole."""
    totals: dict[str, int] = field(default_factory=dict)
    """All residents of every part, where the source gives them for the unit (OQ-6)."""
    estimated: set[str] = field(default_factory=set)
    """Parts whose residents were shared by residential area."""
    by_settlements: set[str] = field(default_factory=set)
    """Units and parts whose municipality their settlements decided."""
    checks: list[Check] = field(default_factory=list)


def _areas(db: Session) -> dict[str, dict[str, dict[str, float]]]:
    """Residential area per crossed unit, settlement and municipality, in m²."""
    out: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    for unit, settlement, mun, area in db.execute(
        text(
            "SELECT c.id, p.code, m.code, "
            "sum(ST_Area(ST_Intersection(ST_Intersection(p.geom, c.geom), m.geom))) AS area "
            "FROM hb_cross c JOIN hb_settlement p ON ST_Intersects(p.geom, c.geom) "
            "JOIN hb_mun m ON ST_Intersects(m.geom, p.geom) "
            "GROUP BY 1, 2, 3 HAVING "
            "sum(ST_Area(ST_Intersection(ST_Intersection(p.geom, c.geom), m.geom))) > :a"
        ),
        {"a": MIN_AREA_M2},
    ):
        out[str(unit)][str(settlement)][str(mun)] = float(area)
    return out


def _block_sides(db: Session) -> dict[str, dict[Place, list[str]]]:
    """Municipality of the building blocks inside each crossed unit, by settlement and code.

    A block is inside a unit under the same condition as a settlement (:func:`_areas`), and its
    municipality is the one that holds most of its area there. The list has one entry per block:
    more than one means that the source uses the same code twice.
    """
    out: dict[str, dict[Place, list[str]]] = defaultdict(lambda: defaultdict(list))
    for unit, settlement, block, mun in db.execute(
        text(
            "WITH s AS (SELECT c.id, b.ctid AS row, b.settlement, b.code, m.code AS mun, "
            "ST_Area(ST_Intersection(ST_Intersection(b.geom, c.geom), m.geom)) AS area "
            "FROM hb_cross c JOIN hb_block b ON ST_Intersects(b.geom, c.geom) "
            "JOIN hb_mun m ON ST_Intersects(m.geom, b.geom)) "
            "SELECT DISTINCT ON (id, row) id, settlement, code, mun FROM s WHERE area > :a "
            "ORDER BY id, row, area DESC, mun"
        ),
        {"a": MIN_AREA_M2},
    ):
        out[str(unit)][(str(settlement), str(block))].append(str(mun))
    return out


def _find_blocks(
    rows: PlaceRows, blocks: Mapping[Place, Sequence[str]]
) -> tuple[dict[Place, str], list[Place], dict[Place, int]]:
    """Find the building blocks that the population rows of a unit name.

    Settlements may number their blocks alike, so a block is found by settlement and code; one
    whose settlement the source does not give, by its code alone. Such a block cannot be the one
    of two settlements: then it is found for neither.

    Args:
        rows: The unit's population rows per place.
        blocks: Municipality of each block inside the unit, from :func:`_block_sides`.

    Returns:
        The municipality per block, the blocks not found, and how often each block with an
        ambiguous code was found.
    """
    side: dict[Place, str] = {}
    missing: list[Place] = []
    repeated: dict[Place, int] = {}
    by_code = Counter(p[1] for p in rows if p[1] and p not in blocks)
    for place in sorted(p for p in rows if p[1]):
        found = [*blocks.get(place, ()), *blocks.get(("", place[1]), ())]
        if not found or (len(found) == 1 and by_code[place[1]] > 1 and place not in blocks):
            missing.append(place)
        elif len(found) > 1:
            repeated[place] = len(found)
        else:
            side[place] = found[0]
    return side, missing, repeated


def _part_geometries(db: Session, unit: str, muns: Sequence[str]) -> Iterator[tuple[str, bytes]]:
    """Cut a crossed unit at the boundaries of ``muns`` (EWKB per municipality).

    Land of the unit in none of ``muns`` is uninhabited; it goes to the nearest part, so the
    parts together cover the unit.
    """
    for mun, geom in db.execute(
        text(
            "WITH u AS (SELECT geom FROM hb_cross WHERE id = :u), "
            "p AS (SELECT m.code, ST_CollectionExtract(ST_Intersection(u.geom, m.geom), 3) AS g "
            "FROM hb_mun m, u WHERE m.code = ANY(:muns)), "
            "rest AS (SELECT (ST_Dump(ST_CollectionExtract(ST_Difference(u.geom, "
            "(SELECT ST_Union(g) FROM p)), 3))).geom AS g FROM u), "
            "near AS (SELECT (SELECT p.code FROM p ORDER BY ST_Distance(p.g, r.g), "
            "ST_Length(ST_Intersection(ST_Boundary(p.g), ST_Boundary(r.g))) DESC, p.code "
            "LIMIT 1) AS code, r.g FROM rest r) "
            "SELECT code, ST_AsEWKB(ST_Union(g)) FROM "
            "(SELECT code, g FROM p UNION ALL SELECT code, g FROM near) s "
            "GROUP BY code ORDER BY code"
        ),
        {"u": unit, "muns": list(muns)},
    ):
        yield str(mun), bytes(geom)


def _percent(shares: Mapping[str, float]) -> str:
    return ", ".join(f"{m} {100 * s:.0f} %" for m, s in shares.items())


def _people(values: Mapping[str, int]) -> str:
    return ", ".join(f"{g} {n}" for g, n in values.items()) or "-"


def _share_total(
    count: int, areas: Mapping[str, Mapping[str, float]], muns: Sequence[str]
) -> dict[str, int]:
    """Share all residents of a split unit among its parts, by residential area (DP-003 step 3a).

    The source gives them for the whole unit only, and residents known only for the whole unit
    are shared like that. Nothing without residential area in any of ``muns``.
    """
    weights = {m: sum(by_mun.get(m, 0.0) for by_mun in areas.values()) for m in muns}
    return share_count(count, weights) if sum(weights.values()) > 0 else {}


def split_units(
    db: Session,
    population: Mapping[str, PlaceRows],
    has_blocks: bool,
    totals: Mapping[str, int] | None = None,
) -> SplitResult:
    """Apply OQ-58 to the units in ``hb_cross`` and put them, whole or as parts, in ``hb_unit``.

    Args:
        db: Session of the base step, with ``hb_mun``, ``hb_unit``, ``hb_cross``,
            ``hb_settlement`` and, if ``has_blocks``, ``hb_block``.
        population: Population rows per unit code.
        has_blocks: Whether the settlements source has building blocks.
        totals: All residents per unit (code or geometry key), where the source gives them.
    """
    out = SplitResult()
    areas = _areas(db)
    blocks = _block_sides(db) if has_blocks else {}
    names = {str(c): str(n) for c, n in db.execute(text("SELECT code, name FROM hb_mun"))}
    whole: list[str] = []
    unknown: list[str] = []
    for unit, code, key, name, source_mun in db.execute(
        text("SELECT id, code, key, name, mun FROM hb_cross ORDER BY id")
    ).all():
        rows = population.get(str(code or ""), {})
        block_side, no_block, repeated = _find_blocks(rows, blocks.get(unit, {}))
        for (settlement, block), count in repeated.items():
            out.checks.append(
                check(
                    "hub.base.duplicate_code",
                    "error",
                    layer="building_blocks",
                    id=f"{settlement}/{block}",
                    count=count,
                )
            )
        missing = sorted(
            {s for s, _ in rows if s and s not in areas[unit]}
            | {f"{s}/{b}" for s, b in no_block if s in areas[unit]}
        )
        if missing:
            out.checks.append(
                check(
                    "hub.base.population_unknown_place",
                    "error",
                    unit=unit,
                    places=", ".join(missing),
                )
            )
        if missing or repeated:
            continue
        if not areas[unit]:
            unknown.append(unit)
            _keep(db, unit, source_mun)
            out.population[unit] = total(rows)
            continue
        shares = share_residents(rows, areas[unit], block_side)
        muns = list(shares.population)
        if len(muns) == 1:
            whole.append(unit)
            _keep(db, unit, muns[0])
            out.population[unit] = shares.population[muns[0]]
            out.by_settlements.add(unit)
            if muns[0] != source_mun:
                out.checks.append(
                    check(
                        "hub.base.unit_municipality",
                        "info",
                        id=unit,
                        municipality=muns[0],
                        source=source_mun or "-",
                    )
                )
            continue
        part_of: dict[str, str] = {}
        for mun, geom in _part_geometries(db, unit, muns):
            part_code = f"{code}-{mun}" if code else None
            part_key = f"{key}@{mun}"
            part = part_code or part_key
            part_of[mun] = part
            db.execute(
                text("INSERT INTO hb_unit VALUES (:c, :k, :n, :m, NULL, ST_GeomFromEWKB(:g))"),
                {
                    "c": part_code,
                    "k": part_key,
                    "n": part_name(name, names[mun]),
                    "m": mun,
                    "g": geom,
                },
            )
            out.population[part] = shares.population[mun] if rows else {}
        parts = list(part_of.values())
        out.parts[unit] = parts
        out.by_settlements.update(parts)
        if shares.by_area or shares.whole_by_area:
            out.estimated.update(parts)
        out.checks.extend(_report(unit, parts, out.population, shares))
        if (everyone := (totals or {}).get(unit)) is not None:
            by_part = _share_total(everyone, areas[unit], muns)
            out.checks.extend(_add_totals(out, unit, part_of, by_part))
    if whole:
        out.checks.append(
            check("hub.base.boundary_uninhabited", "info", count=len(whole), units=", ".join(whole))
        )
    if unknown:
        out.checks.append(
            check(
                "hub.base.boundary_no_settlements",
                "warning",
                count=len(unknown),
                units=", ".join(unknown),
            )
        )
    return out


def _report(
    unit: str, parts: Iterable[str], population: Mapping[str, Mapping[str, int]], shares: Shares
) -> Iterator[Check]:
    """Say into which parts a unit was split and how its residents were shared."""
    yield check(
        "hub.base.unit_split",
        "info",
        id=unit,
        parts="; ".join(f"{p} ({_people(population[p])})" for p in parts),
    )
    for settlement in shares.by_block:
        yield check("hub.base.residents_by_block", "info", id=unit, settlement=settlement)
    for settlement, sides in shares.by_area.items():
        yield check(
            "hub.base.residents_by_area",
            "info",
            id=unit,
            settlement=settlement,
            shares=_percent(sides),
        )
    if shares.whole_by_area:
        yield check(
            "hub.base.residents_unit_by_area",
            "info",
            id=unit,
            shares=_percent(shares.whole_by_area),
        )
    if not (shares.by_block or shares.by_area or shares.whole_by_area):
        yield check("hub.base.residents_by_settlement", "info", id=unit)


def _add_totals(
    out: SplitResult, unit: str, parts: Mapping[str, str], shared: Mapping[str, int]
) -> Iterator[Check]:
    """Store the shared total of each part; leave out one smaller than a group (Spec 01 R5).

    Args:
        out: The result to fill.
        unit: Id of the source unit.
        parts: Id of the part per municipality.
        shared: All residents per municipality, from :func:`_share_total`.
    """
    given = {parts[m]: n for m, n in shared.items()}
    if given:
        out.estimated.update(given)
        yield check(
            "hub.base.total_population_by_area",
            "info",
            id=unit,
            parts="; ".join(f"{p} ({n})" for p, n in given.items()),
        )
    for part, count in given.items():
        if larger := groups_above(count, out.population[part]):
            yield check(
                "hub.base.total_population_part_small",
                "warning",
                id=part,
                total=count,
                groups=", ".join(larger),
            )
        else:
            out.totals[part] = count


def groups_above(total: int, population: Mapping[str, int]) -> list[str]:
    """Groups of a unit larger than all its residents, which cannot be (Spec 01 R5)."""
    return sorted(g for g, n in population.items() if n > total)


def _keep(db: Session, unit: str, municipality: str) -> None:
    """Put a crossed unit back whole, in ``municipality``."""
    db.execute(
        text(
            "INSERT INTO hb_unit SELECT code, key, name, :m, centroid, geom "
            "FROM hb_cross WHERE id = :u"
        ),
        {"u": unit, "m": municipality},
    )


def total(rows: PlaceRows) -> dict[str, int]:
    """Residents per group of a whole unit: the sum over its places."""
    out: dict[str, int] = defaultdict(int)
    for values in rows.values():
        for group, count in values.items():
            out[group] += count
    return dict(out)
