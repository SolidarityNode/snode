"""Find a service (ADR 0025, stages 1 and 2): municipal installations, signed-in users.

Reads the active data version; no address and no personal data are received, stored or
logged: the query is a service, a spatial unit, a mode, the minutes accepted to go
further and optionally a weekday and time. The default of those minutes is set by analysts and
administrators; it is not a parameter of the model and is stored apart from the parameter set
(OQ-57, #241).
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from solidaritynode_core.model import TransportMode
from sqlalchemy import select
from sqlalchemy.orm import Session

from solidaritynode_backend.auth import CurrentUser, Principal, require_role
from solidaritynode_backend.db import get_session
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import DataVersion, User
from solidaritynode_backend.services.find_service import (
    UnknownServiceError,
    UnknownUnitError,
    current_default,
    facility_categories,
    find_service,
    route_to,
    save_default,
)
from solidaritynode_backend.services.study_area import load_study_area

router = APIRouter(prefix="/find-service", tags=["find-service"])

Db = Annotated[Session, Depends(get_session)]
Editor = Annotated[Principal, Depends(require_role("admin", "analyst"))]
#: Whole minutes, 0 or more; a day at most.
ExtraMinutes = Annotated[int, Field(ge=0, le=1440)]
Weekday = Literal["mo", "tu", "we", "th", "fr", "sa", "su"]


class FoundFacilityOut(BaseModel):
    """A facility that offers the service, with its travel time from the chosen unit."""

    facility_id: str
    name: str
    facility_type: str
    travel_time_min: float | None
    open: bool | None
    opening_hours: str | None
    suggested: bool
    #: The suggested facility is not the nearest: it was chosen because it is less burdened.
    less_burdened: bool


class FindServiceOut(BaseModel):
    """The facilities for a service, a unit and a mode, and the one suggested."""

    package_id: str
    package_version: str
    service: str
    unit: str
    mode: Literal["walk", "car"]
    day: Weekday | None
    time: str | None
    #: Minutes accepted to go further than the nearest facility: as asked, or the default.
    extra_minutes: int
    #: Why the burden of the facilities could not be used, so the nearest is suggested:
    #: ``no_run`` when no finished run of the current situation on the active data gives it:
    #: there is none, or the newest is of a model version without facility coverage.
    burden_unavailable: Literal["no_run"] | None
    facilities: list[FoundFacilityOut]
    #: Network edges of the quickest route to the suggested facility, in travel order.
    route_edge_ids: list[str]


class ServiceSearchDefaultIn(BaseModel):
    """The default of the minutes accepted to go further than the nearest facility."""

    extra_minutes: ExtraMinutes


class ServiceSearchDefaultOut(BaseModel):
    """The default in force; 0 minutes, without who and when, until one is set."""

    extra_minutes: int
    set_by: str | None
    set_at: datetime | None
    can_edit: bool


@router.get("", response_model=FindServiceOut)
def find(
    _: CurrentUser,
    db: Db,
    service: Annotated[str, Query(min_length=1, max_length=64)],
    unit: Annotated[str, Query(min_length=1, max_length=64)],
    mode: Literal["walk", "car"],
    day: Weekday | None = None,
    time: Annotated[str | None, Query(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")] = None,
    extra_minutes: Annotated[
        int | None,
        Query(ge=0, le=1440, description="Minutes accepted to go further; the default if absent"),
    ] = None,
) -> FindServiceOut:
    """Return the facilities offering ``service`` with travel times from ``unit`` by ``mode``.

    The suggested one is the least burdened facility that is not closed and at most
    ``extra_minutes`` further than the nearest (OQ-57).
    """
    if (day is None) != (time is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, msg("find.bad_time"))
    dv = db.scalar(select(DataVersion).where(DataVersion.active))
    if dv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("find.no_data"))
    area = load_study_area(db, dv.id)
    if extra_minutes is None:
        default = current_default(db)
        extra_minutes = default.extra_minutes if default else 0
    categories = facility_categories(db, dv.id, service)
    try:
        found = find_service(
            area,
            service,
            unit,
            TransportMode(mode),
            day,
            time,
            extra_minutes=extra_minutes,
            categories=categories,
        )
    except UnknownServiceError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, msg("find.unknown_service", service=service)
        ) from None
    except UnknownUnitError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, msg("find.unknown_unit", unit=unit)
        ) from None
    return FindServiceOut(
        package_id=dv.package_id,
        package_version=dv.version,
        service=service,
        unit=unit,
        mode=mode,
        day=day,
        time=time,
        extra_minutes=extra_minutes,
        burden_unavailable="no_run" if categories is None else None,
        facilities=[FoundFacilityOut(**asdict(f)) for f in found],
        route_edge_ids=next(
            (
                route_to(area, unit, f.facility_id, TransportMode(mode))
                for f in found
                if f.suggested
            ),
            [],
        ),
    )


@router.get("/default", response_model=ServiceSearchDefaultOut)
def get_default(user: CurrentUser, db: Db) -> ServiceSearchDefaultOut:
    """Return the municipality's default of the minutes accepted to go further (OQ-57)."""
    current = current_default(db)
    author = db.get(User, current.created_by) if current and current.created_by else None
    return ServiceSearchDefaultOut(
        extra_minutes=current.extra_minutes if current else 0,
        set_by=author.name if author else None,
        set_at=current.created_at if current else None,
        can_edit=user.can_edit,
    )


@router.put("/default", response_model=ServiceSearchDefaultOut)
def put_default(body: ServiceSearchDefaultIn, user: Editor, db: Db) -> ServiceSearchDefaultOut:
    """Save the default; it changes neither the parameter set nor any run."""
    save_default(db, body.extra_minutes, user.id)
    db.commit()
    return get_default(user, db)
