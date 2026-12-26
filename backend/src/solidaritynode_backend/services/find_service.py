"""Finding a service: facilities that offer it, with travel time and opening state (ADR 0025).

Stages 1 and 2 of the observatory, for signed-in users of an installation. It reads the active data
version only (the baseline, never a scenario) and the same shortest travel times as the model
(:func:`solidaritynode_core.validation.shortest_travel_times`), so the minutes equal the
matrix of a baseline run. Nothing about the person is sent, stored or logged: only the service,
the spatial unit, the mode and optionally a weekday and time.

The suggestion follows OQ-57: the least burdened facility at most some minutes further than the
nearest. The burden is the coverage category of a facility in the newest run of the current
situation (:func:`facility_categories`), so it is an estimate for a typical week.

The opening hours are those of the service at the facility, which may close before the facility
does; a service without hours in the data uses the facility's (OQ-39, weekly hours; #367).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from solidaritynode_core.accessibility import (
    BASELINE_WEIGHT_FORM,
    ServiceOption,
    coverage_burden,
    directed_graph,
    shortest_route,
    suggest_facility,
)
from solidaritynode_core.model import StudyArea, TransportMode
from solidaritynode_core.model.ids import FacilityId, ServiceId, UnitId
from solidaritynode_core.validation import shortest_travel_times
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from solidaritynode_backend.orm import ServiceSearchDefault
from solidaritynode_backend.services.runs import BASELINE_MODEL_ID, baseline_runs

__all__ = [
    "FoundFacility",
    "UnknownServiceError",
    "UnknownUnitError",
    "current_default",
    "facility_categories",
    "find_service",
    "route_to",
    "save_default",
]


class UnknownServiceError(LookupError):
    """The service is not in the data version."""


class UnknownUnitError(LookupError):
    """The spatial unit is not in the data version."""


@dataclass(frozen=True, slots=True)
class FoundFacility:
    """A facility that offers the service, as seen from the chosen unit.

    ``open`` and ``opening_hours`` are of the service there, or of the facility when the service
    has no hours in the data. ``less_burdened`` marks a suggested facility that is not the nearest
    and was chosen for its burden.
    """

    facility_id: str
    name: str
    facility_type: str
    travel_time_min: float | None
    open: bool | None
    opening_hours: str | None
    suggested: bool
    less_burdened: bool


def current_default(db: Session) -> ServiceSearchDefault | None:
    """The default of the minutes accepted to go further, or ``None`` until one is set (OQ-57)."""
    return db.scalar(select(ServiceSearchDefault).order_by(ServiceSearchDefault.id.desc()).limit(1))


def save_default(db: Session, extra_minutes: int, user_id: int) -> None:
    """Save a new default (caller commits); the earlier ones are kept, with who and when.

    Saving the value that already applies changes nothing.
    """
    current = current_default(db)
    if current is None or current.extra_minutes != extra_minutes:
        db.add(ServiceSearchDefault(extra_minutes=extra_minutes, created_by=user_id))
        db.flush()


def facility_categories(
    db: Session, data_version_id: int, service: str
) -> dict[str, str | None] | None:
    """The most likely coverage category of each facility for ``service`` (OQ-46, OQ-57).

    Read from the table ``facility_coverage`` of the newest succeeded Paper 1 run of the current
    situation on the data version, not from a run with the plain cut-off.

    Returns:
        The category per facility (``None`` when no demand reaches it), or ``None`` when there is
        no such run or it has no such table (a run of an earlier model version).
    """
    run = db.scalar(
        baseline_runs(data_version_id, BASELINE_MODEL_ID, BASELINE_WEIGHT_FORM).limit(1)
    )
    if run is None:
        return None
    rows = db.scalar(
        text("SELECT rows FROM run_tables WHERE run_id = :r AND table_name = 'facility_coverage'"),
        {"r": run.id},
    )
    if rows is None:  # a run of a model version without the table
        return None
    return {r["facility_id"]: r.get("category") for r in rows if r["service_id"] == service}


def find_service(
    area: StudyArea,
    service: str,
    unit: str,
    mode: TransportMode,
    day: str | None = None,
    at: str | None = None,
    *,
    extra_minutes: int = 0,
    categories: Mapping[str, str | None] | None = None,
) -> list[FoundFacility]:
    """List the open-in-data facilities that offer ``service`` with times from ``unit``.

    Spec: ADR 0025 (stages 1 and 2), OQ-57; times as in the baseline run (diagnostic model,
    ADR 0024).

    Args:
        area: The study area of the active data version.
        service: Service identifier.
        unit: Spatial unit identifier, the starting place.
        mode: Transport mode of the travel times.
        day: Weekday key (``mo`` … ``su``) for the opening state; with ``at``.
        at: Wall-clock time ``HH:MM`` for the opening state; with ``day``.
        extra_minutes: Minutes accepted to go further than the nearest facility.
        categories: Coverage category per facility (:func:`facility_categories`); ``None`` when
            the burden is not known, and then the nearest is suggested.

    Returns:
        The facilities ordered by travel time (unreachable last), the suggested one flagged.
        ``open`` and ``opening_hours`` follow the hours of ``service`` at the facility, or the
        facility's when the service has none; ``open`` is ``None`` when no time was given or
        neither has hours in the data.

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
    hours_text: dict[str, str | None] = {}
    for f in area.facilities:
        if ServiceId(service) not in f.services:
            continue
        minutes = times.get((UnitId(unit), f.id))
        state: bool | None = None
        own = f.service_hours.get(ServiceId(service))
        hours = f.weekly_hours if own is None else own
        if day is not None and at is not None and hours is not None:
            state = hours.is_open_at(day, at)
        # Without categories every facility has the same burden, so the nearest is suggested.
        burden = coverage_burden(categories.get(str(f.id))) if categories is not None else 0.0
        options.append(ServiceOption(str(f.id), minutes, state, burden))
        rows[str(f.id)] = f
        hours_text[str(f.id)] = f.operating_hours if own is None else own.to_text()
    suggestion = suggest_facility(options, extra_minutes)
    chosen = suggestion.facility_id if suggestion else None
    found = [
        FoundFacility(
            facility_id=o.facility_id,
            name=rows[o.facility_id].name,
            facility_type=rows[o.facility_id].facility_type,
            travel_time_min=o.travel_time_min,
            open=o.open,
            opening_hours=hours_text[o.facility_id],
            suggested=o.facility_id == chosen,
            less_burdened=o.facility_id == chosen
            and suggestion is not None
            and suggestion.less_burdened,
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
