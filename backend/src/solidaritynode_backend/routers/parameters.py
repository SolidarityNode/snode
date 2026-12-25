"""The parameter set screen and its local overrides (ADR 0021 "Local overrides"; #120).

Everyone signed in sees the effective parameter set of the active data version; analysts and
administrators save override sets. Saving never changes the package: it creates the next
immutable override set ``N`` (``<package> <version>+local.<N>``).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from solidaritynode_core.uncertainty import EXPERT_WIDENING, describe_row
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from solidaritynode_backend.auth import CurrentUser, Principal, require_role
from solidaritynode_backend.db import get_session
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import (
    DataVersion,
    ParameterOverrideRow,
    ParameterOverrideSet,
    User,
)
from solidaritynode_backend.schemas.parameters import (
    DescribeIn,
    DescribeOut,
    OverrideOut,
    OverrideSetIn,
    OverrideSetOut,
    ParameterInfoOut,
    ParameterSetOut,
    ProblemsOut,
    ReconciledOut,
    SavedOut,
    ServiceRowOut,
    ValueRowOut,
)
from solidaritynode_backend.services.parameter_overrides import (
    OverrideRow,
    effective_set,
    key_of,
    normalise,
    override_rows,
    package_rows,
    reconcile,
    save_override_set,
    validate_overrides,
)
from solidaritynode_backend.services.parameter_set import (
    KEY_COLUMNS,
    PARAMETERS,
    ParameterSetError,
    check_numbers,
)

router = APIRouter(prefix="/parameter-set", tags=["parameters"])
Db = Annotated[Session, Depends(get_session)]
Editor = Annotated[Principal, Depends(require_role("admin", "analyst"))]


def _active(db: Session) -> DataVersion:
    dv = db.scalar(select(DataVersion).where(DataVersion.active))
    if dv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.no_data"))
    if not package_rows(db, dv)[0]:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, msg("run.no_parameter_set", version=dv.version)
        )
    return dv


def _rows(body: OverrideSetIn) -> list[OverrideRow]:
    return [
        OverrideRow(o.kind, normalise(o.kind, o.row), None, o.from_operation_data)
        for o in body.overrides
    ]


def _widening(values: list[dict[str, str]]) -> float:
    """The set's factor for expert ranges (OQ-45 point 4): 1 when it has no row."""
    for r in values:
        if r["parameter"] == EXPERT_WIDENING and r.get("family") == "fixed":
            return float(r["value"])
    return 1.0


def _describe(
    row: dict[str, str], widening: float = 1.0
) -> tuple[float | None, float | None, float | None]:
    try:
        return describe_row(row, widening=widening)
    except (ValueError, KeyError):
        return None, None, None


@router.get("", response_model=ParameterSetOut)
def get_parameter_set(user: CurrentUser, db: Db) -> ParameterSetOut:
    """Return the effective parameter set of the active data version, with its overrides.

    Each ``values`` row has its median and 90 % interval (Spec 01 R30); the history lists the
    saved override sets; ``reconcile`` lists the overrides whose package row changed,
    disappeared or no longer resolves after a package change.
    """
    dv = _active(db)
    effective = effective_set(db, dv)
    values, services = package_rows(db, dv)
    package = {key_of("values", r): r for r in values} | {
        key_of("services", r): r for r in services
    }
    value_rows = []
    widening = _widening(effective.values)
    for r in effective.values:
        key = key_of("values", r)
        # An expert's range is described as it is drawn, widened (OQ-45 point 4).
        median, low, high = _describe(r, widening)
        value_rows.append(
            ValueRowOut(
                parameter=r["parameter"],
                key={c: r[c] for c in KEY_COLUMNS if r[c]},
                effective=r,
                package=package.get(key),
                overridden=key in effective.overridden,
                median=median,
                low=low,
                high=high,
                widened_by=widening
                if widening != 1.0
                and r.get("source_level") == "expert"
                and r.get("family") in ("pert", "triangular")
                else None,
            )
        )
    service_rows = [
        ServiceRowOut(
            service_id=r["service_id"],
            effective=r,
            package=package.get(key_of("services", r)),
            overridden=key_of("services", r) in effective.overridden,
        )
        for r in effective.services
    ]
    counts = dict(
        db.execute(
            select(ParameterOverrideRow.set_id, func.count()).group_by(ParameterOverrideRow.set_id)
        ).all()
    )
    sets = [
        OverrideSetOut(
            version=s.version,
            created_at=s.created_at,
            created_by=name,
            note=s.note,
            rows=int(counts.get(s.id, 0)),
        )
        for s, name in db.execute(
            select(ParameterOverrideSet, User.name)
            .outerjoin(User, User.id == ParameterOverrideSet.created_by)
            .where(ParameterOverrideSet.package_id == dv.package_id)
            .order_by(ParameterOverrideSet.version.desc())
        ).all()
    ]
    return ParameterSetOut(
        data_version_id=dv.id,
        package_id=dv.package_id,
        package_version=dv.version,
        version=effective.version,
        sha256=effective.sha256,
        override_set=effective.override_set,
        can_edit=user.can_edit,
        values=value_rows,
        services=service_rows,
        overrides=[
            OverrideOut(kind=o.kind, row=o.row, from_operation_data=o.from_operation_data)
            for o in override_rows(db, dv.package_id, effective.override_set)
        ],
        sets=sets,
        reconcile=[
            ReconciledOut(
                row_no=r.row_no,
                kind=r.override.kind,
                row=r.override.row,
                status=r.status,
                package_row=r.package_row,
            )
            for r in reconcile(db, dv)
        ],
        parameters=[
            ParameterInfoOut(
                code=code,
                required=list(spec.required),
                optional=list(spec.optional),
                families=sorted(spec.families),
                share=spec.share,
                unit=spec.unit,
            )
            for code, spec in PARAMETERS.items()
        ],
    )


@router.post("/validate", response_model=ProblemsOut)
def validate(body: OverrideSetIn, _: Editor, db: Db) -> ProblemsOut:
    """Check an override set against the active data version without saving it."""
    return ProblemsOut(problems=validate_overrides(db, _active(db), _rows(body)))


@router.post(
    "/overrides",
    response_model=SavedOut,
    status_code=status.HTTP_201_CREATED,
    responses={422: {"description": "The override set has problems; each names its row"}},
)
def save(body: OverrideSetIn, user: Editor, db: Db) -> SavedOut:
    """Save the whole override set as the next immutable version ``N`` (ADR 0021)."""
    dv = _active(db)
    try:
        n = save_override_set(db, dv, _rows(body), note=body.note, created_by=user.id)
    except ParameterSetError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": msg("params.invalid"), "problems": str(exc).split("\n")},
        ) from exc
    db.commit()
    return SavedOut(override_set=n, version=f"{dv.package_id} {dv.version}+local.{n}")


@router.post("/describe", response_model=DescribeOut)
def describe(body: DescribeIn, _: CurrentUser, db: Db) -> DescribeOut:
    """Median and 90 % interval of one row, for the form to say the numbers in words.

    An expert's range is described as it will be drawn, widened by the active set's factor
    (OQ-45 point 4).
    """
    row: dict[str, Any] = normalise("values", body.row)
    try:
        widening = _widening(effective_set(db, _active(db)).values)
    except HTTPException:  # no active data version: the row as written
        widening = 1.0
    try:
        check_numbers("row", row)
        median, low, high = describe_row(row, widening=widening)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return DescribeOut(median=median, low=low, high=high)
