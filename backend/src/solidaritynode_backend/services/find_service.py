"""Finding a service: facilities that offer it, with travel time and opening state (ADR 0025).

Stage 1 of the observatory, for signed-in users of an installation. It reads the active data
version only (the baseline, never a scenario) and the same shortest travel times as the model
(:func:`solidaritynode_core.validation.shortest_travel_times`), so the minutes equal the
matrix of a baseline run. Nothing about the person is sent, stored or logged: only the service,
the spatial unit, the mode and optionally a weekday and time.
"""

from __future__ import annotations

from dataclasses import dataclass

from solidaritynode_core.accessibility import (
    ServiceOption,
    directed_graph,
    shortest_route,
    suggest_facility,
)
from solidaritynode_core.model import StudyArea, TransportMode
from solidaritynode_core.model.ids import FacilityId, ServiceId, UnitId
from solidaritynode_core.validation import shortest_travel_times

__all__ = [
    "FoundFacility",
    "UnknownServiceError",
    "UnknownUnitError",
    "find_service",
    "route_to",
]


class UnknownServiceError(LookupError):
    """The service is not in the data version."""


class UnknownUnitError(LookupError):
    """The spatial unit is not in the data version."""


@dataclass(frozen=True, slots=True)
class FoundFacility:
    """A facility that offers the service, as seen from the chosen unit."""

    facility_id: str
    name: str
    facility_type: str
    travel_time_min: float | None
    open: bool | None
    opening_hours: str | None
    suggested: bool


def find_service(
    area: StudyArea,
    service: str,
    unit: str,
    mode: TransportMode,
    day: str | None = None,
    at: str | None = None,
) -> list[FoundFacility]:
    """List the open-in-data facilities that offer ``service`` with times from ``unit``.

    Spec: ADR 0025 (stage 1); times as in the baseline run (diagnostic model, ADR 0024).

    Args:
        area: The study area of the active data version.
        service: Service identifier.
        unit: Spatial unit identifier, the starting place.
        mode: Transport mode of the travel times.
        day: Weekday key (``mo`` … ``su``) for the opening state; with ``at``.
        at: Wall-clock time ``HH:MM`` for the opening state; with ``day``.

    Returns:
        The facilities ordered by travel time (unreachable last), the suggested one flagged.
        ``open`` is ``None`` when no time was given or the facility has no hours in the data.

    Raises:
        UnknownServiceError: If ``service`` is not in ``area``.
        UnknownUnitError: If ``unit`` is not in ``area``.
    """
    if ServiceId(service) not in {s.id for s in area.services}:
        raise UnknownServiceError(service)
    if UnitId(unit) not in {u.id for u in area.units}:
        raise UnknownUnitError(unit)
    times = shortest_travel_times(area, mode)
    options: list[ServiceOption] = []
    rows = {}
    for f in area.facilities:
        if ServiceId(service) not in f.services:
            continue
        minutes = times.get((UnitId(unit), f.id))
        state: bool | None = None
        if day is not None and at is not None and f.weekly_hours is not None:
            state = f.weekly_hours.is_open_at(day, at)
        options.append(ServiceOption(str(f.id), minutes, state))
        rows[str(f.id)] = f
    chosen = suggest_facility(options)
    found = [
        FoundFacility(
            facility_id=o.facility_id,
            name=rows[o.facility_id].name,
            facility_type=rows[o.facility_id].facility_type,
            travel_time_min=o.travel_time_min,
            open=o.open,
            opening_hours=rows[o.facility_id].operating_hours,
            suggested=o.facility_id == chosen,
        )
        for o in options
    ]
    found.sort(key=lambda x: (x.travel_time_min is None, x.travel_time_min or 0.0, x.facility_id))
    return found


def route_to(area: StudyArea, unit: str, facility: str, mode: TransportMode) -> list[str]:
    """Return the network edges of the quickest route from ``unit`` to ``facility`` by ``mode``.

    Spec: ADR 0025 (the map of Find a service). The same network and weights as the travel
    times of :func:`find_service`, so the route takes exactly the minutes shown.

    Args:
        area: The study area of the active data version.
        unit: Spatial unit identifier, the starting place.
        facility: Facility identifier.
        mode: Transport mode.

    Returns:
        Edge ids in travel order; empty when the facility cannot be reached or stands at the
        unit's own node.
    """
    graph = directed_graph(area.edges, mode)
    start = area.unit_nodes.get(UnitId(unit))
    end = area.facility_nodes.get(FacilityId(facility))
    if start is None or end is None:
        return []
    return list(shortest_route(graph, start, end) or ())
