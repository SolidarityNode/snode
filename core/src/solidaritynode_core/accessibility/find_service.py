"""Finding a service: the facility to suggest to a resident (ADR 0025, stage 1).

A resident, or an analyst for a resident, asks where a service can be had from a spatial unit.
The options are the facilities that offer the service, each with its travel time by the chosen
mode and whether it is open at the chosen time. The suggestion is the nearest option that is
not closed. The rule takes the **burden** of each option as an input, so that the coverage of
a facility can be added in v0.3 (OQ-57, ADR 0025 stage 2) without changing the callers; at
stage 1 every option has the same burden and the burden only breaks ties.

Invariants: a facility's state is not an area's coverage (3), and travel times carry their mode
(the caller states it; this module only compares minutes).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

__all__ = ["ServiceOption", "suggest_facility"]


@dataclass(frozen=True, slots=True)
class ServiceOption:
    """One facility that offers the service, seen from the chosen spatial unit.

    Attributes:
        facility_id: Facility identifier.
        travel_time_min: Minutes from the unit to the facility by the chosen mode; ``None``
            when the facility cannot be reached on the network.
        open: ``True`` or ``False`` at the chosen time; ``None`` when the facility has no
            opening hours in the data (it is then not excluded).
        burden: How burdened the facility is, higher is more burdened; the same for all
            facilities at stage 1.
    """

    facility_id: str
    travel_time_min: float | None
    open: bool | None
    burden: float = 0.0


def suggest_facility(options: Sequence[ServiceOption]) -> str | None:
    """Return the facility to suggest: the nearest reachable one that is not closed.

    Spec: ADR 0025 (stage 1). Options that are unreachable, or known to be closed, are never
    suggested. Among the others the smallest travel time wins; equal times are broken by the
    smaller burden, then by the facility identifier, so the answer does not depend on order.

    Args:
        options: The facilities that offer the service, with travel time in minutes, opening
            state and burden.

    Returns:
        The facility identifier, or ``None`` when no option qualifies.
    """
    candidates = [
        o
        for o in options
        if o.open is not False
        and o.travel_time_min is not None
        and math.isfinite(o.travel_time_min)
    ]
    if not candidates:
        return None
    best = min(candidates, key=lambda o: (o.travel_time_min or 0.0, o.burden, o.facility_id))
    return best.facility_id
