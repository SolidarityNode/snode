"""Previews of scenario changes: start, follow, read, delete (ADR 0017; #157).

A preview is the calculation of a run without saving anything. Request handlers only queue it for
the worker (ADR 0006). Analysts and administrators can start one, and only who started it can read
it; for everyone else it does not exist (404). There is no list, export or comparison.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from solidaritynode_core.model import get_registry
from sqlalchemy import RowMapping, select
from sqlalchemy.orm import Session

from solidaritynode_backend.auth import Principal, require_role
from solidaritynode_backend.config import Settings, get_settings
from solidaritynode_backend.db import get_session
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import DataVersion
from solidaritynode_backend.routers.runs import (
    difference_of_medians,
    inputs_refused,
    with_current_situation,
)
from solidaritynode_backend.schemas.api import (
    IndicatorOut,
    ResultRow,
    ScenarioPreviewIn,
    ScenarioPreviewOut,
)
from solidaritynode_backend.services.previews import (
    PREVIEW_KEEP,
    create_preview,
    current_situation_run,
    delete_preview,
    preview_results,
    read_preview,
)
from solidaritynode_backend.services.runs import RunInputError

router = APIRouter(prefix="/previews", tags=["previews"])

Db = Annotated[Session, Depends(get_session)]
Editor = Annotated[Principal, Depends(require_role("analyst", "admin"))]


def _own(db: Session, preview_id: uuid.UUID, user: Principal) -> RowMapping:
    """The user's preview, or 404; reading it starts its time again."""
    row = read_preview(db, preview_id, user.id)
    db.commit()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.preview_not_found"))
    return row


def _out(db: Session, row: RowMapping) -> ScenarioPreviewOut:
    inputs: dict[str, Any] = row["inputs"]
    model = get_registry().get(inputs["model_id"])
    current = current_situation_run(db, inputs)
    return ScenarioPreviewOut(
        **{k: v for k, v in row.items() if k not in ("inputs", "ready")},
        data_version_id=inputs["data_version_id"],
        package_id=inputs["package_id"],
        package_version=inputs["package_version"],
        model_id=model.id,
        model_version=inputs["model_version"],
        diagnostic=model.diagnostic,
        all_residents=model.reads_parameter_set,
        seed=inputs["seed"],
        n_samples=inputs["config"]["n_samples"],
        w_form=inputs["config"].get("w_form"),
        interval_quantiles=inputs["config"]["interval_quantiles"],
        parameter_set_version=inputs.get("parameter_set_version"),
        parameter_set_sha256=inputs.get("parameter_set_sha256"),
        reference_period=inputs.get("reference_period"),
        current_situation_run_id=current.id if current else None,
        indicators=[IndicatorOut(**i) for i in inputs.get("indicators", [])],
        diagnostics=inputs.get("diagnostics"),
        kept_minutes=PREVIEW_KEEP.total_seconds() / 60,
    )


@router.post(
    "",
    response_model=ScenarioPreviewOut,
    status_code=status.HTTP_201_CREATED,
    responses={422: {"description": "The changes do not resolve against the active data"}},
)
def start_preview(
    body: ScenarioPreviewIn,
    user: Editor,
    db: Db,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioPreviewOut:
    """Queue a preview of scenario changes on the active data version.

    It computes what a run of the same changes, seed and configuration would, and is refused for
    the same reasons. The user's earlier preview with the same ``editor_id`` is stopped and
    deleted. Nothing is saved: no scenario version and no run.
    """
    dv = db.scalar(select(DataVersion).where(DataVersion.active))
    if dv is None:
        raise HTTPException(status.HTTP_409_CONFLICT, msg("error.no_data"))
    try:
        preview_id = create_preview(
            db,
            settings,
            body.body,
            dv,
            owner_id=user.id,
            editor_id=body.editor_id,
            seed=body.seed,
            config=body.config.model_dump(exclude_none=True),
        )
    except RunInputError as exc:
        raise inputs_refused(exc, dv) from None
    db.commit()
    return _out(db, _own(db, preview_id, user))


@router.get("/{preview_id}", response_model=ScenarioPreviewOut)
def get_preview(preview_id: uuid.UUID, user: Editor, db: Db) -> ScenarioPreviewOut:
    """Return the user's preview with its status, progress and settings.

    404 when it was replaced, deleted, or not read for ``kept_minutes``.
    """
    return _out(db, _own(db, preview_id, user))


@router.get(
    "/{preview_id}/results",
    response_model=list[ResultRow],
    responses={409: {"description": "The preview has not succeeded"}},
)
def get_preview_results(
    preview_id: uuid.UUID,
    user: Editor,
    db: Db,
    group: Annotated[str | None, Query()] = None,
    service: Annotated[str | None, Query()] = None,
    indicator: Annotated[str | None, Query()] = None,
) -> list[ResultRow]:
    """Summary values with their range, as ``GET /runs/{id}/results`` (core units only).

    The value without the changes and the difference come from ``current_situation_run_id`` and
    are empty without one; ``diagnostic-v0`` computes both situations itself.
    """
    row = _own(db, preview_id, user)
    if not row["ready"]:
        raise HTTPException(status.HTTP_409_CONFLICT, msg("error.preview_not_ready"))
    inputs = row["inputs"]
    rows = [
        ResultRow(**r, difference=difference_of_medians(r["median"], r["baseline"]))
        for r in preview_results(
            db, preview_id, inputs["data_version_id"], group, service, indicator
        )
    ]
    return with_current_situation(
        db, rows, current_situation_run(db, inputs), group, service, indicator
    )


@router.delete("/{preview_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_preview(preview_id: uuid.UUID, user: Editor, db: Db) -> None:
    """Stop and delete the user's preview with its results: cancel, or leaving the editor."""
    deleted = delete_preview(db, preview_id, user.id)
    db.commit()
    if not deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.preview_not_found"))
