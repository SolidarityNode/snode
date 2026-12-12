"""Find a service (ADR 0025, stage 1): municipal installations, signed-in users.

Reads the active data version; no address and no personal data are received, stored or
logged: the query is a service, a spatial unit, a mode and optionally a weekday and time.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from solidaritynode_core.model import TransportMode
from sqlalchemy import select
from sqlalchemy.orm import Session

from solidaritynode_backend.auth import CurrentUser
from solidaritynode_backend.db import get_session
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import DataVersion
from solidaritynode_backend.services.find_service import (
    UnknownServiceError,
    UnknownUnitError,
    find_service,
    route_to,
)
from solidaritynode_backend.services.study_area import load_study_area

router = APIRouter(prefix="/find-service", tags=["find-service"])

Db = Annotated[Session, Depends(get_session)]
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


class FindServiceOut(BaseModel):
    """The facilities for a service, a unit and a mode, and the one suggested."""

    package_id: str
    package_version: str
    service: str
    unit: str
    mode: Literal["walk", "car"]
    day: Weekday | None
    time: str | None
    facilities: list[FoundFacilityOut]
    #: Network edges of the quickest route to the suggested facility, in travel order.
    route_edge_ids: list[str]


@router.get("", response_model=FindServiceOut)
def find(
    _: CurrentUser,
    db: Db,
    service: Annotated[str, Query(min_length=1, max_length=64)],
    unit: Annotated[str, Query(min_length=1, max_length=64)],
    mode: Literal["walk", "car"],
    day: Weekday | None = None,
    time: Annotated[str | None, Query(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")] = None,
) -> FindServiceOut:
    """Return the facilities offering ``service`` with travel times from ``unit`` by ``mode``."""
    if (day is None) != (time is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, msg("find.bad_time"))
    dv = db.scalar(select(DataVersion).where(DataVersion.active))
    if dv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("find.no_data"))
    area = load_study_area(db, dv.id)
    try:
        found = find_service(area, service, unit, TransportMode(mode), day, time)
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
