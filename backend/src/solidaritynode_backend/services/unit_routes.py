"""The nearest facility and quickest route of every unit of a run (#254).

Computed on request from the run's data version and scenario version, with the same network,
closures and facilities as the run (:func:`solidaritynode_core.validation.nearest_routes`), so
the minutes equal the run's travel times. Nothing is stored: the run stays as it is.
"""

from __future__ import annotations

from solidaritynode_core.model import TransportMode
from solidaritynode_core.model.ids import ServiceId
from solidaritynode_core.validation import UnitRoutes, nearest_routes
from sqlalchemy.orm import Session

from solidaritynode_backend.orm import Run, ScenarioVersion
from solidaritynode_backend.schemas.scenario import ScenarioBody
from solidaritynode_backend.services.study_area import load_study_area

__all__ = ["UnknownRouteServiceError", "unit_routes"]


class UnknownRouteServiceError(LookupError):
    """The service is not in the run's data version."""


def unit_routes(db: Session, run: Run, service: str, mode: TransportMode) -> list[UnitRoutes]:
    """Return the nearest facility and route of each core unit, with and without the scenario.

    Spec: ADR 0024, ADR 0025; the diagnostic travel times of the run (``diagnostic-v0``).

    Args:
        db: Database session.
        run: The run whose data version and scenario version are used.
        service: Service identifier.
        mode: Transport mode.

    Raises:
        UnknownRouteServiceError: If ``service`` is not in the run's data version.
    """
    area = load_study_area(db, run.data_version_id)
    if ServiceId(service) not in {s.id for s in area.services}:
        raise UnknownRouteServiceError(service)
    version = db.get(ScenarioVersion, (run.scenario_id, run.scenario_version))
    if version is None:
        raise RuntimeError("scenario version not found")
    scenario = ScenarioBody.model_validate(version.body).to_core(str(run.id), version.name)
    return nearest_routes(area, scenario, ServiceId(service), mode)
