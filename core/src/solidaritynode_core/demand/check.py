"""Import check: a group's demand above all residents' at the most likely values (OQ-45).

OQ-45 point 6: on import, the package is checked at the most likely value of every parameter
row. A unit where a group's estimated demand ``Pop_g · r_g · k_g`` exceeds the demand of all
residents ``Pop · r · k`` is reported with the unit, group and service (a warning, never a
correction; Spec 01 R7).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import numpy as np

from solidaritynode_core.demand.estimate import ALL_RESIDENTS
from solidaritynode_core.uncertainty.sampling import (
    MissingParameterError,
    ParameterDraws,
    ParameterRow,
)

__all__ = ["GroupAboveAllAtMostLikely", "UnitPopulation", "groups_above_all", "most_likely"]


def most_likely(row: ParameterRow) -> float:
    """The most likely value of a row (its mode; ADR 0021 families).

    ``fixed``: the value; ``pert`` and ``triangular``: ``most_likely``; ``beta``: its mode
    ``(α − 1) / (α + β − 2)`` when ``α, β > 1``, else its mean; ``lognormal``: its mode
    ``median · exp(−ln² gsd)``.

    Spec: OQ-45 point 6; ADR 0021.
    """
    p = row.numbers
    if row.family == "fixed":
        return p["value"]
    if row.family in ("pert", "triangular"):
        return p["most_likely"]
    if row.family == "beta":
        a, b = p["alpha"], p["beta"]
        return (a - 1) / (a + b - 2) if a > 1 and b > 1 else a / (a + b)
    return float(p["median"] * np.exp(-(np.log(p["gsd"]) ** 2)))


@dataclass(frozen=True)
class UnitPopulation:
    """Residents of one spatial unit (Spec 01 R5).

    Attributes:
        unit: Unit id.
        municipality: Its municipality, for rows keyed by municipality.
        total: All residents.
        groups: Residents per group.
    """

    unit: str
    municipality: str | None
    total: float
    groups: Mapping[str, float]


@dataclass(frozen=True)
class GroupAboveAllAtMostLikely:
    """A unit, group and service whose group demand exceeds all residents' (OQ-45 point 6).

    Attributes:
        unit: Unit id.
        group: Group id.
        service: Service id.
        group_demand: ``Pop_g · r_g · k_g`` at the most likely values, service units per week.
        all_demand: ``Pop · r · k`` of all residents, same unit.
    """

    unit: str
    group: str
    service: str
    group_demand: float
    all_demand: float


def groups_above_all(
    rows: Iterable[ParameterRow],
    units: Iterable[UnitPopulation],
    services: Iterable[str],
) -> list[GroupAboveAllAtMostLikely]:
    """Units where a group's demand exceeds all residents' at the most likely values.

    The rows that apply are chosen as in a run (ADR 0021, most specific key); a group or all
    residents without the rows they need is skipped (it is not computed in a run either).

    Args:
        rows: The parameter set.
        units: Residents per unit (all residents and per group).
        services: Services of the package.

    Returns:
        One entry per unit, group and service where the group exceeds all residents, sorted.

    Spec: Spec 01 R5, R7; OQ-45 point 6; OQ-6.
    """
    table = tuple(rows)
    draws = ParameterDraws(table, {r.label: np.array([most_likely(r)]) for r in table}, n=1, seed=0)

    def demand(group: str, service: str, unit: UnitPopulation) -> float | None:
        where = {"unit": unit.unit, "municipality": unit.municipality}
        try:
            r = draws.resolve("demand_rate", group=group, service=service, **where)
            k = draws.resolve("intensity", group=group, service=service)
        except MissingParameterError:
            return None
        people = unit.total if group == ALL_RESIDENTS else unit.groups.get(group, 0.0)
        return float(people * r[0] * k[0])

    found = []
    service_list = sorted(services)
    for unit in sorted(units, key=lambda u: u.unit):
        for service in service_list:
            everyone = demand(ALL_RESIDENTS, service, unit)
            if everyone is None:
                continue
            for group in sorted(unit.groups):
                own = demand(group, service, unit)
                if own is not None and own > everyone:
                    found.append(
                        GroupAboveAllAtMostLikely(unit.unit, group, service, own, everyone)
                    )
    return found
