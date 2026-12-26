"""Data versions, map layers and data package import (ADR 0013; admin for imports)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import bindparam, select, text
from sqlalchemy.orm import Session

from solidaritynode_backend.auth import CurrentUser, Principal, require_role
from solidaritynode_backend.config import Settings, get_settings
from solidaritynode_backend.db import get_session
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import DataVersion, Run, ScenarioVersion
from solidaritynode_backend.schemas.api import (
    AvailablePackage,
    CatalogOut,
    CoverageOut,
    DataVersionOut,
    ImportIn,
    ImportOut,
    LayerLicenceOut,
    PreviewIn,
    PreviewOut,
    RevalidationOut,
    StorageOut,
    StoredRunOut,
    TransitLineOut,
)
from solidaritynode_backend.services.packages import (
    FEATURE_LAYERS,
    TRANSIT_TABLES,
    PackageError,
    activate_version,
    active_package_id,
    available_packages,
    available_path,
    import_package,
    opened_package,
    preview_package,
    read_package,
    stage_upload,
    staged_path,
)
from solidaritynode_backend.services.retention import expires_at, samples_state
from solidaritynode_backend.services.samples import inputs_path
from solidaritynode_backend.services.study_area import is_open
from solidaritynode_backend.services.submissions import mark_imported
from solidaritynode_backend.services.transit import transit_lines

router = APIRouter(tags=["data"])

Db = Annotated[Session, Depends(get_session)]
Config = Annotated[Settings, Depends(get_settings)]
Admin = Annotated[Principal, Depends(require_role("admin"))]

MAX_UPLOAD_BYTES = 64 * 1024 * 1024


def data_version_out(db: Session, dv: DataVersion) -> DataVersionOut:
    """Build the API view of a data version."""
    coverage = [
        CoverageOut(municipality_id=m, layer=layer, status=s, layer_version=v)
        for m, layer, s, v in db.execute(
            text(
                "SELECT municipality_id, layer, status, layer_version FROM data_coverage "
                "WHERE data_version_id = :dv ORDER BY municipality_id, layer"
            ),
            {"dv": dv.id},
        )
    ]
    warned = sorted(
        {
            r[0]
            for r in db.execute(
                text("SELECT unit_id FROM data_warnings WHERE data_version_id = :dv"),
                {"dv": dv.id},
            )
        }
    )
    m = dv.manifest
    return DataVersionOut(
        id=dv.id,
        package_id=dv.package_id,
        version=dv.version,
        schema_version=dv.schema_version,
        created=dv.created,
        active=dv.active,
        imported_at=dv.imported_at,
        synthetic=bool(m.get("synthetic", False)),
        study_area=m.get("study_area", {}),
        changelog=m.get("changelog", []),
        processing_notes=m.get("processing_notes", []),
        sources=m.get("sources", []),
        layer_licences=[
            LayerLicenceOut(
                layer=name,
                licence=str(e.get("licence", "")),
                attribution=str(e.get("attribution", "")),
            )
            for name, e in sorted(m.get("layers", {}).items())
        ],
        coverage=coverage,
        edge_effect_units=warned,
    )


def _get_dv(db: Session, data_version_id: int) -> DataVersion:
    dv = db.get(DataVersion, data_version_id)
    if dv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.data_version_not_found"))
    return dv


@router.get("/data-versions", response_model=list[DataVersionOut])
def list_data_versions(_: CurrentUser, db: Db) -> list[DataVersionOut]:
    """List imported data versions, newest first."""
    rows = db.scalars(select(DataVersion).order_by(DataVersion.imported_at.desc()))
    return [data_version_out(db, dv) for dv in rows]


@router.get(
    "/data-versions/active",
    response_model=DataVersionOut,
    responses={404: {"description": "No data package imported yet"}},
)
def active_data_version(_: CurrentUser, db: Db) -> DataVersionOut:
    """Return the active data version."""
    dv = db.scalar(select(DataVersion).where(DataVersion.active))
    if dv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.no_data"))
    return data_version_out(db, dv)


@router.get("/data-versions/{data_version_id}", response_model=DataVersionOut)
def get_data_version(data_version_id: int, _: CurrentUser, db: Db) -> DataVersionOut:
    """Return one data version."""
    return data_version_out(db, _get_dv(db, data_version_id))


@router.get("/data-versions/{data_version_id}/catalog", response_model=CatalogOut)
def catalog(data_version_id: int, _: CurrentUser, db: Db) -> CatalogOut:
    """Return the groups and services of a data version."""
    _get_dv(db, data_version_id)
    out: dict[str, list[dict[str, Any]]] = {"groups": [], "services": []}
    for table, props in db.execute(
        text(
            "SELECT table_name, properties FROM data_records WHERE data_version_id = :dv "
            "AND table_name IN ('groups', 'services') ORDER BY table_name, row_no"
        ),
        {"dv": data_version_id},
    ):
        out[table].append(
            {k: (v or None) if k == "max_acceptable_wait" else v for k, v in props.items()}
        )
    return CatalogOut.model_validate(out)


@router.get("/data-versions/{data_version_id}/transit", response_model=list[TransitLineOut])
def transit(data_version_id: int, _: CurrentUser, db: Db) -> list[TransitLineOut]:
    """Return the public transport lines of a data version: stops, days and trips (#64).

    Empty when the package has no timetable (the class without a car then walks, R11).
    """
    _get_dv(db, data_version_id)
    tables: dict[str, list[dict[str, Any]]] = {}
    for table, props in db.execute(
        text(
            "SELECT table_name, properties FROM data_records WHERE data_version_id = :dv "
            "AND table_name IN :tables ORDER BY table_name, row_no"
        ).bindparams(bindparam("tables", expanding=True)),
        {"dv": data_version_id, "tables": list(TRANSIT_TABLES)},
    ):
        tables.setdefault(table, []).append(props)
    names = {
        fid: str(props.get("name") or fid)
        for fid, props in db.execute(
            text(
                "SELECT feature_id, properties FROM data_features WHERE data_version_id = :dv "
                "AND layer = 'transit_stops'"
            ),
            {"dv": data_version_id},
        )
    }
    return [TransitLineOut.model_validate(line) for line in transit_lines(tables, names)]


# Data imported before #250 stored the edge-effect warning as an English sentence.
_OLD_EDGE_DETAIL = re.compile(r"^Neighbouring municipality (\S+) has no facility data")


def _neighbour(detail: str) -> str:
    """The neighbouring municipality of an edge-effect warning (OQ-28)."""
    old = _OLD_EDGE_DETAIL.match(detail)
    return old.group(1) if old else detail


@router.get("/data-versions/{data_version_id}/layers/{layer}")
def layer_geojson(data_version_id: int, layer: str, _: CurrentUser, db: Db) -> dict[str, Any]:
    """Return one layer as GeoJSON in EPSG:4326 for the map.

    Every feature keeps its stable id and metadata (role, quality, valid_from/valid_to) plus
    ``closed``; spatial units also carry ``edge_effect_warning`` and
    ``edge_effect_neighbours``, the neighbouring municipalities without facility data (OQ-28).
    """
    if layer not in FEATURE_LAYERS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.unknown_layer", layer=layer))
    dv = _get_dv(db, data_version_id)
    warnings: dict[str, list[str]] = {}
    for unit, detail in db.execute(
        text("SELECT unit_id, detail FROM data_warnings WHERE data_version_id = :dv"),
        {"dv": dv.id},
    ):
        warnings.setdefault(unit, []).append(_neighbour(detail))
    features = []
    for fid, props, geometry in db.execute(
        text(
            "SELECT feature_id, properties, ST_AsGeoJSON(ST_Transform(geom, 4326), 7) "
            "FROM data_features WHERE data_version_id = :dv AND layer = :layer "
            "ORDER BY feature_id"
        ),
        {"dv": dv.id, "layer": layer},
    ):
        props = {k: v for k, v in props.items() if not k.startswith("_")}
        props["closed"] = not is_open(props, dv.created)
        if layer == "spatial_units":
            props["edge_effect_warning"] = fid in warnings
            props["edge_effect_neighbours"] = sorted(warnings.get(fid, []))
        features.append(
            {"type": "Feature", "id": fid, "properties": props, "geometry": json.loads(geometry)}
        )
    return {"type": "FeatureCollection", "features": features}


@router.get("/storage", response_model=StorageOut)
def storage(_: Admin, db: Db, settings: Config) -> StorageOut:
    """Disk usage of the results volume, and every run with samples (ADR 0017).

    Each run shows its file size, when its samples expire (or that they are kept or deleted),
    so an administrator can switch keep on (``PUT /runs/{id}/samples/keep``).
    """
    runs_dir = settings.results_dir / "runs"
    files = [p for p in runs_dir.rglob("*.parquet") if p.is_file()] if runs_dir.exists() else []
    usage = shutil.disk_usage(settings.results_dir) if settings.results_dir.exists() else None
    return StorageOut(
        results_dir=str(settings.results_dir),
        runs_with_samples=int(
            db.scalar(text("SELECT count(*) FROM runs WHERE samples_path IS NOT NULL")) or 0
        ),
        # One samples file per run; the bytes also count each run's input draws (#75).
        samples_files=sum(1 for p in files if p.name == "samples.parquet"),
        samples_bytes=sum(p.stat().st_size for p in files),
        total_bytes=usage.total if usage else None,
        free_bytes=usage.free if usage else None,
        retention_days=settings.samples_retention_days,
        runs=_stored_runs(db, settings),
    )


def _stored_runs(db: Session, settings: Settings) -> list[StoredRunOut]:
    runs = db.scalars(
        select(Run).where(Run.samples_sha256.is_not(None)).order_by(Run.created_at.desc())
    ).all()
    out = []
    for run in runs:
        version = db.get(ScenarioVersion, (run.scenario_id, run.scenario_version))
        path = Path(run.samples_path) if run.samples_path else None
        state = samples_state(db, run)
        out.append(
            StoredRunOut(
                run_id=run.id,
                scenario_name=version.name if version else "",
                package_version=run.package_version,
                created_at=run.created_at,
                # The samples and, next to them, the input draws (#75).
                samples_bytes=sum(
                    f.stat().st_size for f in (path, inputs_path(path)) if f.is_file()
                )
                if state == "available" and path and path.is_file()
                else None,
                samples_state=state,
                samples_expires_at=expires_at(run, settings),
                samples_deleted_at=run.samples_deleted_at,
                samples_keep=run.samples_keep,
            )
        )
    return out


@router.get("/packages/available", response_model=list[AvailablePackage])
def list_available(_: Admin, settings: Config) -> list[AvailablePackage]:
    """List packages offered for import from the server's package directory."""
    return [AvailablePackage(**p) for p in available_packages(settings)]


def _preview(db: Session, path: Path, source: str, staging_id: str | None) -> PreviewOut:
    try:
        with opened_package(path) as directory:
            content = read_package(directory)
    except PackageError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    preview = preview_package(db, content)
    return PreviewOut(staging_id=staging_id, source=source, **preview)


@router.post("/packages/preview", response_model=PreviewOut)
def preview_available(body: PreviewIn, _: Admin, db: Db, settings: Config) -> PreviewOut:
    """Validate a server package and preview its changes against the active version."""
    try:
        path = available_path(settings, body.name)
    except PackageError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return _preview(db, path, body.name, None)


@router.post(
    "/packages/upload",
    response_model=PreviewOut,
    openapi_extra={
        "requestBody": {
            "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}},
            "required": True,
        }
    },
)
async def preview_upload(request: Request, _: Admin, db: Db, settings: Config) -> PreviewOut:
    """Upload a package archive (``.zip`` or ``.tar.gz`` body), validate it and preview it."""
    data = await request.body()
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, msg("error.empty_upload"))
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, msg("error.upload_too_large"))
    staging_id = stage_upload(settings, data)
    path = staged_path(settings, staging_id)
    return await run_in_threadpool(_preview, db, path, "upload", staging_id)


@router.post("/packages/import", response_model=ImportOut)
def confirm_import(body: ImportIn, admin: Admin, db: Db, settings: Config) -> ImportOut:
    """Import a previewed package in one transaction and make it the active data version."""
    try:
        if body.name:
            path = available_path(settings, body.name)
        elif body.staging_id:
            path = staged_path(settings, body.staging_id)
        else:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, msg("error.package_or_staging")
            )
        with opened_package(path) as directory:
            content = read_package(directory)
        active = active_package_id(db)
        if (
            active is not None
            and active != content.package_id
            and body.confirm_package_id != content.package_id
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                msg("error.other_study_area", package=content.package_id, active=active),
            )
        outcome = import_package(db, settings, content, admin.id)
        if settings.deployment_mode == "municipality":
            mark_imported(db)  # submissions published in this version (ADR 0014 Part A)
    except PackageError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.commit()
    return ImportOut(
        data_version_id=outcome.data_version_id,
        noop=outcome.noop,
        baseline_run_id=outcome.baseline_run_id,
        revalidation=[RevalidationOut(**r) for r in outcome.revalidation],
    )


@router.post(
    "/data-versions/{data_version_id}/activate",
    response_model=ImportOut,
    responses={409: {"description": "The data version is already active"}},
)
def activate_data_version(
    data_version_id: int, admin: Admin, db: Db, settings: Config
) -> ImportOut:
    """Make an earlier imported data version active again (rollback).

    Like an import, this gives that data a baseline run (a finished one with the same inputs is
    reused, else one is queued) and revalidates every scenario.
    """
    try:
        outcome = activate_version(db, settings, data_version_id, admin.id)
    except KeyError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, msg("error.data_version_not_found")
        ) from None
    except PackageError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    db.commit()
    return ImportOut(
        data_version_id=outcome.data_version_id,
        noop=False,
        baseline_run_id=outcome.baseline_run_id,
        revalidation=[RevalidationOut(**r) for r in outcome.revalidation],
    )
