"""Finding a service: the facility to suggest to a resident (ADR 0025, stages 1 and 2; OQ-57).

A resident, or an analyst for a resident, asks where a service can be had from a spatial unit.
The options are the facilities that offer the service, each with its travel time by the chosen
mode and whether it is open at the chosen time. Among the options that are not closed and at
most ``X`` minutes further than the nearest of them, the suggestion is the least burdened one;
on a tie, the nearest. With ``X`` = 0 it is the nearest.

The rule takes the **burden** of each option as a number and does not know where it comes from.
Today :func:`coverage_burden` gives it from the coverage category of the facility in a typical
week (OQ-46); another source can replace it without changing the rule or its callers.

Invariants: a facility's state is not an area's coverage (3), and travel times carry their mode
(the caller states it; this module only compares minutes).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from solidaritynode_core.accessibility.coverage import COVERAGE_CATEGORIES

__all__ = ["ServiceOption", "Suggestion", "coverage_burden", "suggest_facility"]

_SAME_MINUTES = 1e-9
"""Differences of minutes below this are floating-point noise, not a longer trip."""


@dataclass(frozen=True, slots=True)
class ServiceOption:
    """One facility that offers the service, seen from the chosen spatial unit.

    Attributes:
        facility_id: Facility identifier.
        travel_time_min: Minutes from the unit to the facility by the chosen mode; ``None``
            when the facility cannot be reached on the network.
        open: ``True`` or ``False`` at the chosen time; ``None`` when the facility has no
            opening hours in the data (it is then not excluded).
        burden: How burdened the facility is for this service, higher is more burdened (for
            example :func:`coverage_burden`); the same for all facilities when it is not known.
    """

    facility_id: str
    travel_time_min: float | None
    open: bool | None
    burden: float = 0.0


@dataclass(frozen=True, slots=True)
class Suggestion:
    """The facility to suggest and why (OQ-57).

    Attributes:
        facility_id: The suggested facility.
        less_burdened: ``True`` when it is further than the nearest facility that is not closed
            and was chosen because it is less burdened; ``False`` when it is the nearest.
    """

    facility_id: str
    less_burdened: bool


def coverage_burden(category: str | None) -> float:
    """Return the burden of a facility from its most likely coverage category (OQ-57).

    Spec: ADR 0025 (stage 2); OQ-57, OQ-46.

    Args:
        category: One of :data:`~solidaritynode_core.accessibility.coverage.COVERAGE_CATEGORIES`,
            or ``None`` for a facility without one (no demand reaches it).

    Returns:
        0 for the best category (90 % and above), 1 for the middle one and 2 for the worst
        (below 70 %). A facility without a category counts as the worst one, so it is never
        preferred for its burden.

    Raises:
        ValueError: If ``category`` is not a coverage category.
    """
    if category is None:
        category = COVERAGE_CATEGORIES[0]
    return float(len(COVERAGE_CATEGORIES) - 1 - COVERAGE_CATEGORIES.index(category))


def suggest_facility(
    options: Sequence[ServiceOption], accepted_extra_min: float = 0.0
) -> Suggestion | None:
    """Return the facility to suggest: the least burdened one near enough to the nearest (OQ-57).

    Spec: ADR 0025 (stages 1 and 2); OQ-57. Options that are unreachable, or known to be closed,
    are never suggested and do not count as the nearest. Of the others, those at most
    ``accepted_extra_min`` minutes further than the nearest are kept, and the one with the
    smallest burden wins; a tie is broken by the smaller travel time, then by the facility
    identifier, so the answer does not depend on order.

    Args:
        options: The facilities that offer the service, with travel time in minutes, opening
            state and burden.
        accepted_extra_min: Minutes the person accepts to go further than the nearest facility
            (``X`` of OQ-57), 0 or more; 0 suggests the nearest.

    Returns:
        The suggestion, or ``None`` when no option qualifies.

    Raises:
        ValueError: If ``accepted_extra_min`` is negative or not finite.
    """
    if not (math.isfinite(accepted_extra_min) and accepted_extra_min >= 0):
        raise ValueError("accepted_extra_min must be 0 or more")
    reachable = [
        (o.travel_time_min, o)
        for o in options
        if o.open is not False
        and o.travel_time_min is not None
        and math.isfinite(o.travel_time_min)
    ]
    if not reachable:
        return None
    nearest = min(minutes for minutes, _ in reachable)
    limit = nearest + accepted_extra_min + _SAME_MINUTES
    minutes, best = min(
        ((m, o) for m, o in reachable if m <= limit),
        key=lambda x: (x[1].burden, x[0], x[1].facility_id),
    )
    return Suggestion(best.facility_id, less_burdened=minutes > nearest + _SAME_MINUTES)
