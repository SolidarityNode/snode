"""Base step of onboarding a municipality (Spec 00 §3 Onboarding; DP-003): a background job.

For one municipality plus the candidate area of its buffer (``hub_buffer_rule``; OQ-28), the
job reads the latest registered sources of boundaries, spatial units, network,
population, groups and services **as streams** (a bounding-box prefilter skips rows far from the
area; national files are never loaded whole), selects the features of the area in PostGIS,
assigns **stable ids**, runs the checks and upserts the result into ``hub_features`` in **one
transaction**:

* **ids**: the source's official code where it exists (``municipality_code``, ``unit_code``,
  ``node_code``, ``edge_code``); a unit or edge without a code gets a hub id (``HU-…``,
  ``HE-…``) that is found again by the SHA-256 of its source geometry, so a rerun or a
  neighbour's onboarding reuses it. A feature already present (from an earlier onboarding) is
  reused, never duplicated; one whose source data changed is updated; one that disappeared from
  the part of the source this step read is **closed** (``valid_to``), never deleted.
* **selection**: for the ``travel_time`` rule (default; OQ-28 decision 1) the **candidate
  area**: the municipalities and units within the distance a car covers within the time limit
  at :data:`CANDIDATE_SPEED_KMH`. That is one leg of the buffer, municipality to facility; the
  second, facility to competing unit, is in the area of the facility's own municipality, which
  has its base step before any facility enters the hub (DP-003 step 2). The buffer itself (what
  is reachable within the limit on the network) is selected when a package is published
  (DP-006). Alternatives: whole neighbouring
  municipalities, or units within a distance of the core municipality. Spatial units are
  whatever the registered source holds (communities, census blocks, grid cells); nothing
  assumes a kind of unit (the choice for large
  municipalities is open for the Paper 1 spec, ADR 0013). Network nodes inside the selected
  units are kept, and edges whose two ends are kept.
* **units across a boundary** (OQ-58, :mod:`.split`): with a registered ``settlements`` source, a
  unit with residents in two municipalities is split at the boundary; one crossed only over
  uninhabited land stays whole, in the municipality of its settlements.
* **all residents** (OQ-6): the optional column ``total_population`` of the spatial units goes
  with each unit; the parts of a split unit share it by residential area.
* **origins** (R13a, OQ-51; :mod:`.origins`): with a registered ``origins`` source, the places where
  the residents of each unit live, with their node and their share, are checked and stored as the
  source gives them.
* **direction** (ADR 0024, :mod:`.direction`): times per direction, or a direction field per
  mode or for cars (OSM, ArcGIS, INSPIRE or QGIS values); without one, the same time both ways
  (reported).
* **corrections** (:mod:`.edges`): values of an edge corrected in the hub are put back on the edge
  the source gives (DP-003 step 5c).
* **checks**: CRS (other CRSs are reprojected and reported), geometry validity, duplicate or
  missing codes, network connectivity per mode (strongly connected components: units whose node
  cannot come back from the main network, cannot reach it, or neither; warnings), population
  (every unit and group, no negative values, totals per municipality equal to the source
  rows), and facilities of the area whose node is no longer their nearest open one (warning;
  only an import changes a facility). Errors stop the step: nothing is stored and the report says
  why.
* **unit nodes**: a source column ``centroid_node_code`` is used if present; otherwise the
  network node nearest to a point inside the unit (an assumption recorded in the report and in
  DP-003, not a method choice).

A rerun with the same sources changes nothing (idempotent). The record lists inputs with
versions and checksums, parameters, outputs (ids added, changed, closed per layer) and checks.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import math
import re
from collections import defaultdict
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from solidaritynode_core.accessibility import slope_may_count_twice
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from solidaritynode_backend.config import Settings
from solidaritynode_backend.gpkg import GeoPackageError, iter_layer
from solidaritynode_backend.jobs import JobCancelledError, JobContext, JobRunner
from solidaritynode_backend.messages import msg
from solidaritynode_backend.services.hub.common import (
    BASE_NOTE,
    Check,
    HubError,
    add_record,
    check,
    ensure_municipality,
    finish_record,
    jsonb,
    set_status,
)
from solidaritynode_backend.services.hub.direction import MODES, direction_columns, edge_direction
from solidaritynode_backend.services.hub.edges import (
    apply_corrections,
    connectivity_checks,
    network_edge,
)
from solidaritynode_backend.services.hub.origins import OriginRow, read_origins, with_origins
from solidaritynode_backend.services.hub.sources import (
    OPTIONAL_TYPES,
    PROCESSED_TYPES,
    TOTAL_POPULATION,
    has_total_population,
    latest_sources,
    source_input,
    source_path,
)
from solidaritynode_backend.services.hub.split import (
    WHOLE,
    PlaceRows,
    SplitResult,
    groups_above,
    set_aside_crossing,
    split_units,
    total,
)

__all__ = [
    "BASE_JOB_KIND",
    "BaseOutcome",
    "boundary_municipalities",
    "run_base",
    "start_base",
]

log = logging.getLogger("solidaritynode.hub")

BASE_JOB_KIND = "hub_onboard_base"
BATCH = 1000
_CRS = re.compile(r"^EPSG:(\d{4,6})$")


@dataclass
class BaseOutcome:
    """What the base step found and changed."""

    checks: list[Check] = field(default_factory=list)
    layers: dict[str, dict[str, Any]] = field(default_factory=dict)
    area: list[str] = field(default_factory=list)
    affected: set[str] = field(default_factory=set)

    @property
    def errors(self) -> list[Check]:
        """Checks that stop the step."""
        return [c for c in self.checks if c["severity"] == "error"]


# --- Starting the job ----------------------------------------------------------------------


CANDIDATE_SPEED_KMH = 130.0
"""Speed bound of the ``travel_time`` rule's candidate area, in km/h (the motorway limit in
Greece): no car route reaches farther than this within the time limit (DP-003 step 2)."""


def candidate_distance_m(time_limit_min: float) -> float:
    """Straight-line radius of the ``travel_time`` candidate area, in metres (DP-003 step 2).

    Args:
        time_limit_min: The buffer's time limit in minutes (OQ-28).

    Returns:
        ``time_limit_min`` at :data:`CANDIDATE_SPEED_KMH`, in metres.
    """
    return time_limit_min / 60.0 * CANDIDATE_SPEED_KMH * 1000.0


def _table(source: Mapping[str, Any], index: int = 0) -> tuple[str, int]:
    """Return the table name and EPSG code of a registered GeoPackage source."""
    tables = list(source["details"]["tables"].items())
    name, info = tables[index]
    match = _CRS.match(str(info["crs"]))
    if not match:
        raise HubError("hub.base.crs_unknown", source=source["name"], crs=info["crs"])
    return name, int(match.group(1))


def _network_tables(source: Mapping[str, Any]) -> tuple[tuple[str, int], tuple[str, int]]:
    tables = source["details"]["tables"]
    nodes = next(n for n, i in tables.items() if "node_code" in i["columns"])
    edges = next(n for n, i in tables.items() if "edge_code" in i["columns"])
    names = list(tables)
    return _table(source, names.index(nodes)), _table(source, names.index(edges))


def boundary_municipalities(settings: Settings, db: Session) -> list[tuple[str, str]]:
    """Return ``(code, name)`` of every municipality in the latest boundaries source.

    Reads attributes row by row (no geometry is decoded or kept); empty if no boundaries source
    is registered.
    """
    source = latest_sources(db).get("boundaries")
    if source is None:
        return []
    table, _ = _table(source)
    out = []
    for attrs, _ in iter_layer(source_path(settings, source), table):
        out.append((str(attrs.get("municipality_code") or ""), str(attrs.get("name") or "")))
    return sorted(o for o in out if o[0])


def start_base(
    db: Session,
    settings: Settings,
    runner: JobRunner,
    municipality_id: str,
    user_id: int | None,
) -> tuple[int, str]:
    """Queue the base step for a municipality; return ``(record id, job id)``.

    Raises:
        HubError: If a needed source type is not registered, the municipality is not in the
            boundaries source, or a base step for it is already queued or running.
    """
    latest = latest_sources(db)
    if missing := [t for t in PROCESSED_TYPES if t not in latest]:
        raise HubError("hub.base.missing_sources", layers=", ".join(missing))
    names = dict(boundary_municipalities(settings, db))
    if municipality_id not in names:
        raise HubError("hub.error.municipality_unknown", status=404, municipality=municipality_id)
    busy = db.execute(
        text(
            "SELECT 1 FROM hub_onboarding o JOIN jobs j ON j.id = o.last_job_id "
            "WHERE o.municipality_id = :m AND j.status IN ('queued', 'running')"
        ),
        {"m": municipality_id},
    ).first()
    if busy:
        raise HubError("hub.base.already_running", status=409, municipality=municipality_id)
    ensure_municipality(db, municipality_id, names[municipality_id])
    record_id = add_record(
        db,
        "onboarding_base",
        note=BASE_NOTE,
        municipality_id=municipality_id,
        inputs=[
            source_input(latest[t]) for t in (*PROCESSED_TYPES, *OPTIONAL_TYPES) if t in latest
        ],
        parameters={
            "municipality_id": municipality_id,
            "buffer_rule": settings.hub_buffer_rule,
            "buffer_distance_m": settings.hub_buffer_distance_m
            if settings.hub_buffer_rule == "distance"
            else None,
            "buffer_time_limit_min": settings.hub_buffer_time_limit_min
            if settings.hub_buffer_rule == "travel_time"
            else None,
            "crs": settings.hub_crs,
        },
        user_id=user_id,
    )
    job_id = runner.submit(
        BASE_JOB_KIND,
        {"record_id": record_id, "municipality_id": municipality_id, "user_id": user_id},
    )
    db.execute(
        text("UPDATE hub_processing_records SET job_id = CAST(:j AS uuid) WHERE id = :id"),
        {"j": job_id, "id": record_id},
    )
    db.execute(
        text("UPDATE hub_onboarding SET last_job_id = CAST(:j AS uuid) WHERE municipality_id = :m"),
        {"j": job_id, "m": municipality_id},
    )
    return record_id, job_id


# --- The job -------------------------------------------------------------------------------


def run_base(
    engine: Engine, settings: Settings, ctx: JobContext, payload: Mapping[str, Any]
) -> None:
    """Worker handler of ``hub_onboard_base``: one transaction; cancel or failure stores nothing."""
    record_id = int(payload["record_id"])
    with Session(engine) as db:
        try:
            outcome = _base(db, settings, ctx, payload)
        except BaseException as exc:
            db.rollback()
            if isinstance(exc, JobCancelledError):
                entry = check("hub.base.cancelled", "error")
            else:
                entry = check("hub.base.crashed", "error", detail=str(exc) or type(exc).__name__)
            with Session(engine) as fail:
                finish_record(
                    fail,
                    record_id,
                    status="failed",
                    checks=[entry],
                    summary=entry["message"],
                    job_id=ctx.job_id,
                )
                fail.commit()
            raise
        if outcome.errors:
            db.rollback()
            finish_record(
                db,
                record_id,
                status="failed",
                checks=outcome.checks,
                outputs={"area_municipalities": outcome.area},
                summary=msg("hub.base.stopped", errors=len(outcome.errors)),
                job_id=ctx.job_id,
            )
            db.commit()
            return
        counts = {
            k: sum(len(v[k]) for v in outcome.layers.values())
            for k in ("added", "changed", "closed")
        }
        finish_record(
            db,
            record_id,
            status="succeeded",
            checks=outcome.checks,
            outputs={"area_municipalities": outcome.area, "layers": outcome.layers},
            affected=outcome.affected,
            changed=bool(outcome.affected),
            summary=msg(
                "hub.base.summary",
                municipality=payload["municipality_id"],
                added=counts["added"],
                changed=counts["changed"],
                closed=counts["closed"],
            ),
            job_id=ctx.job_id,
        )
        set_status(
            db,
            str(payload["municipality_id"]),
            "base_ready",
            payload.get("user_id"),
            msg("hub.base.status_note", record=record_id),
            only_from=("not_started",),
        )
        db.commit()


@dataclass
class _Sources:
    boundaries: dict[str, Any]
    spatial_units: dict[str, Any]
    network: dict[str, Any]
    population: dict[str, Any]
    groups: dict[str, Any]
    services: dict[str, Any]
    settlements: dict[str, Any] | None = None
    origins: dict[str, Any] | None = None


def _load_sources(db: Session, record_id: int) -> tuple[_Sources, dict[str, Any]]:
    row = db.execute(
        text("SELECT inputs, parameters FROM hub_processing_records WHERE id = :id"),
        {"id": record_id},
    ).one()
    by_type = {}
    for item in row.inputs:
        source = (
            db.execute(text("SELECT * FROM hub_sources WHERE id = :id"), {"id": item["source_id"]})
            .mappings()
            .one()
        )
        by_type[str(source["layer_type"])] = dict(source)
    return (
        _Sources(
            **{t: by_type[t] for t in PROCESSED_TYPES},
            settlements=by_type.get("settlements"),
            origins=by_type.get("origins"),
        ),
        dict(row.parameters),
    )


def _geom_sql(src_srid: int, hub_srid: int, param: str = "g") -> str:
    base = f"ST_GeomFromWKB(:{param}, {src_srid})"
    return base if src_srid == hub_srid else f"ST_Transform({base}, {hub_srid})"


type BBox = tuple[float, float, float, float]


def _bbox(db: Session, geom_sql: str, srid: int, params: Mapping[str, Any]) -> BBox:
    """Bounding box ``(min_x, min_y, max_x, max_y)`` of a hub-CRS geometry in ``srid``.

    The sides of the box get extra points before they are reprojected: a side that is straight in
    one CRS is curved in the other, so its corners alone would leave a strip out.
    """
    row = db.execute(
        text(
            "SELECT ST_XMin(b), ST_YMin(b), ST_XMax(b), ST_YMax(b) FROM "
            "(SELECT ST_Transform(ST_Segmentize(e, greatest(ST_Perimeter(e) / 400, 1)), "
            f"{srid}) AS b FROM (SELECT ST_Envelope({geom_sql}) AS e) o) s"
        ),
        dict(params),
    ).one()
    return (float(row[0]), float(row[1]), float(row[2]), float(row[3]))


def _insert(db: Session, sql: str, rows: list[dict[str, Any]]) -> None:
    for start in range(0, len(rows), BATCH):
        db.execute(text(sql), rows[start : start + BATCH])


def _stream_gpkg(
    path: Path, table: str, bbox: BBox | None
) -> Iterator[tuple[dict[str, Any], bytes | None]]:
    try:
        yield from iter_layer(path, table, bbox)
    except GeoPackageError as exc:
        raise HubError("hub.base.source_unreadable", detail=str(exc)) from None


def _base(
    db: Session, settings: Settings, ctx: JobContext, payload: Mapping[str, Any]
) -> BaseOutcome:
    record_id = int(payload["record_id"])
    core = str(payload["municipality_id"])
    sources, params = _load_sources(db, record_id)
    hub = settings.hub_srid
    rule = str(params.get("buffer_rule") or "whole_neighbouring_municipalities")
    distance = float(params.get("buffer_distance_m") or 0.0)
    if rule == "travel_time":
        # The candidate area: as the crow flies, as far as a car gets within the limit.
        distance = candidate_distance_m(float(params["buffer_time_limit_min"]))
        rule = "distance"
    out = BaseOutcome()
    ctx.progress(0.02)

    for ddl in (
        "CREATE TEMP TABLE hb_mun (code text, name text, geom geometry, valid boolean) "
        "ON COMMIT DROP",
        "CREATE TEMP TABLE hb_unit (code text, key text, name text, mun text, centroid text, "
        "geom geometry) ON COMMIT DROP",
        "CREATE TEMP TABLE hb_node (code text, kind text, elevation double precision, "
        "geom geometry) ON COMMIT DROP",
        "CREATE TEMP TABLE hb_edge (code text, key text, a text, b text, len double precision, "
        "walk double precision, car double precision, walk_tf double precision, "
        "car_tf double precision, closable boolean, steps boolean, geom geometry) "
        "ON COMMIT DROP",
    ):
        db.execute(text(ddl))

    # 1. Boundaries: find the core municipality, then its neighbours inside its bounding box.
    b_path = source_path(settings, sources.boundaries)
    b_table, b_srid = _table(sources.boundaries)
    if b_srid != hub:
        out.checks.append(
            check(
                "hub.base.reprojected",
                "info",
                source=sources.boundaries["name"],
                source_crs=f"EPSG:{b_srid}",
                crs=f"EPSG:{hub}",
            )
        )
    core_wkb = None
    for attrs, wkb in _stream_gpkg(b_path, b_table, None):
        if str(attrs.get("municipality_code") or "") == core:
            core_wkb = wkb
            break
    if core_wkb is None:
        raise HubError("hub.error.municipality_unknown", municipality=core)
    margin = distance if rule == "distance" else 0.0
    core_geom = _geom_sql(b_srid, hub)
    box = _bbox(db, f"ST_Expand({core_geom}, {margin})", b_srid, {"g": core_wkb})
    rows: list[dict[str, Any]] = []
    for attrs, wkb in _stream_gpkg(b_path, b_table, box):
        code = str(attrs.get("municipality_code") or "").strip()
        if not code or wkb is None:
            out.checks.append(check("hub.base.municipality_without_code", "warning"))
            continue
        rows.append({"c": code, "n": str(attrs.get("name") or code), "g": wkb})
    _insert(
        db,
        f"INSERT INTO hb_mun VALUES (:c, :n, {_geom_sql(b_srid, hub)}, NULL)",
        rows,
    )
    db.execute(text("UPDATE hb_mun SET valid = ST_IsValid(geom)"))
    for (code,) in db.execute(text("SELECT code FROM hb_mun WHERE NOT valid ORDER BY code")):
        out.checks.append(
            check("hub.base.invalid_geometry", "error", layer="municipalities", id=code)
        )
    if rule == "distance":
        selected_sql = (
            "SELECT m.code FROM hb_mun m, hb_mun c WHERE c.code = :core "
            "AND (m.code = :core OR ST_DWithin(m.geom, c.geom, :d))"
        )
    else:
        selected_sql = (
            "SELECT m.code FROM hb_mun m, hb_mun c WHERE c.code = :core "
            "AND (m.code = :core OR ST_Intersects(m.geom, c.geom))"
        )
    selected = sorted(
        {str(r[0]) for r in db.execute(text(selected_sql), {"core": core, "d": distance})}
    )
    out.area = selected
    ctx.progress(0.15)

    # 2. Spatial units of the selected municipalities (or within the distance of the core).
    u_path = source_path(settings, sources.spatial_units)
    u_table, u_srid = _table(sources.spatial_units)
    box = _bbox(
        db,
        "(SELECT ST_Collect(geom) FROM hb_mun WHERE code = ANY(:sel))",
        u_srid,
        {"sel": selected},
    )
    rows = []
    seen_units: set[str] = set()
    all_residents: dict[str, object] = {}  # as the source has it, per unit code or geometry key
    for attrs, wkb in _stream_gpkg(u_path, u_table, box):
        if wkb is None:
            continue
        code = str(attrs.get("unit_code") or "").strip()
        key = "geom:" + hashlib.sha256(wkb).hexdigest()
        seen_units.add(code or key)
        all_residents[code or key] = attrs.get(TOTAL_POPULATION)
        rows.append(
            {
                "c": code or None,
                "k": key,
                "n": str(attrs.get("name") or code or ""),
                "m": str(attrs.get("municipality_code") or "").strip(),
                "cn": str(attrs.get("centroid_node_code") or "").strip() or None,
                "g": wkb,
            }
        )
    _insert(
        db,
        f"INSERT INTO hb_unit VALUES (:c, :k, :n, :m, :cn, {_geom_sql(u_srid, hub)})",
        rows,
    )
    crossing = 0
    if sources.settlements is None:
        out.checks.append(check("hub.base.no_settlements", "info"))
    else:  # 2a. Units a municipal boundary crosses are decided after their population (OQ-58).
        _add_municipalities(db, b_path, b_table, b_srid, hub, out)
        if not out.errors:  # an invalid municipality stops the step; do not cut units with it
            crossing = set_aside_crossing(db, selected)
    _select_units(db, rule, core, selected, distance)
    every = "hb_unit"
    if crossing:
        every = (
            "(SELECT code, key, geom FROM hb_unit UNION ALL SELECT code, key, geom FROM hb_cross) u"
        )
    for code, n in db.execute(
        text(
            f"SELECT code, count(*) FROM {every} WHERE code IS NOT NULL "
            "GROUP BY code HAVING count(*) > 1"
        )
    ):
        out.checks.append(
            check("hub.base.duplicate_code", "error", layer="spatial_units", id=code, count=n)
        )
    for (code,) in db.execute(
        text(f"SELECT coalesce(code, key) FROM {every} WHERE NOT ST_IsValid(geom) ORDER BY 1")
    ):
        out.checks.append(
            check("hub.base.invalid_geometry", "error", layer="spatial_units", id=code)
        )
    if u_srid != hub:
        out.checks.append(
            check(
                "hub.base.reprojected",
                "info",
                source=sources.spatial_units["name"],
                source_crs=f"EPSG:{u_srid}",
                crs=f"EPSG:{hub}",
            )
        )
    ctx.progress(0.3)

    # 3. Population (CSV, streamed): rows of the selected and the crossed units only.
    source_codes = {
        str(r[0]) for r in db.execute(text(f"SELECT code FROM {every} WHERE code IS NOT NULL"))
    }
    groups = _catalogue(settings, sources.groups, "group_id")
    rows_by_unit, pop_checks = _population(settings, sources.population, source_codes, groups)
    out.checks.extend(pop_checks)
    population = {unit: total(places) for unit, places in rows_by_unit.items()}
    source_ids = [str(r[0]) for r in db.execute(text(f"SELECT coalesce(code, key) FROM {every}"))]
    totals, total_checks = _total_population(all_residents, source_ids, population)

    # 3a. Split the crossed units with residents in more than one municipality (OQ-58).
    split = SplitResult()
    if crossing and sources.settlements is not None:
        if out.errors:
            return out
        has_blocks = _load_settlements(db, settings, sources.settlements, hub, out)
        if out.errors:
            return out
        split = split_units(db, rows_by_unit, has_blocks, totals)
        out.checks.extend(split.checks)
        if out.errors:
            return out
        for source_unit, parts in split.parts.items():
            seen_units.discard(source_unit)
            seen_units.update(parts)
            population.pop(source_unit, None)
        population |= split.population
        totals |= split.totals
        _select_units(db, rule, core, selected, distance)
    unit_count = int(
        db.execute(
            text("SELECT count(*) FROM hb_unit WHERE mun = :core"), {"core": core}
        ).scalar_one()
    )
    if unit_count == 0:
        out.checks.append(check("hub.base.no_units", "error", municipality=core))
    unit_codes = {
        str(r[0]): str(r[1])
        for r in db.execute(text("SELECT code, mun FROM hb_unit WHERE code IS NOT NULL"))
    }
    out.checks.extend(_population_summary(population, unit_codes, groups))
    out.checks.extend(total_checks)
    kept = [
        str(r[0]) for r in db.execute(text("SELECT coalesce(code, key) FROM hb_unit ORDER BY 1"))
    ]
    if not has_total_population(sources.spatial_units):
        out.checks.append(check("hub.source.no_total_population", "warning"))
    elif without := [u for u in kept if u not in totals]:
        out.checks.append(
            check(
                "hub.base.total_population_missing",
                "warning",
                count=len(without),
                units=", ".join(without),
            )
        )
    ctx.progress(0.45)

    # 4. Network: nodes inside the selected units, edges with both ends kept.
    n_path = source_path(settings, sources.network)
    (n_table, n_srid), (e_table, e_srid) = _network_tables(sources.network)
    box = _bbox(db, "(SELECT ST_Collect(geom) FROM hb_unit)", n_srid, {})
    rows = []
    for attrs, wkb in _stream_gpkg(n_path, n_table, box):
        code = str(attrs.get("node_code") or "").strip()
        if not code or wkb is None:
            out.checks.append(check("hub.base.node_without_code", "error"))
            continue
        try:  # metres (schema 2.1; #91); absent or empty: unknown
            elevation = _optional_float(attrs.get("elevation_m"))
        except (TypeError, ValueError):
            out.checks.append(check("hub.base.elevation_value", "error", id=code))
            continue
        rows.append(
            {"c": code, "k": str(attrs.get("kind") or "junction"), "e": elevation, "g": wkb}
        )
    _insert(db, f"INSERT INTO hb_node VALUES (:c, :k, :e, {_geom_sql(n_srid, hub)})", rows)
    seen_nodes = {r["c"] for r in rows}
    box = _bbox(db, "(SELECT ST_Collect(geom) FROM hb_unit)", e_srid, {})
    rows = []
    seen_edges: set[str] = set()
    has_direction = False
    one_way = dict.fromkeys(MODES, 0)
    for raw_attrs, wkb in _stream_gpkg(n_path, e_table, box):
        if wkb is None:
            continue
        attrs = {str(k).lower(): v for k, v in raw_attrs.items()}
        has_direction = has_direction or bool(direction_columns(attrs))
        code = str(attrs.get("edge_code") or "").strip()
        key = "geom:" + hashlib.sha256(wkb).hexdigest()
        seen_edges.add(code or key)
        try:
            direction = edge_direction(attrs)
        except (TypeError, ValueError):  # a time that is not a number
            out.checks.append(check("hub.base.edge_values", "error", id=code or key))
            continue
        for column, value in direction.unknown:
            out.checks.append(
                check(
                    "hub.base.direction_unknown",
                    "warning",
                    id=code or key,
                    column=column,
                    value=value,
                )
            )
        for mode, (there, back) in direction.times.items():
            if (there is None) != (back is None):
                one_way[mode] += 1
        rows.append(
            {
                "c": code or None,
                "k": key,
                "a": str(attrs.get("from_node") or ""),
                "b": str(attrs.get("to_node") or ""),
                "l": attrs.get("length_m"),
                "w": direction.times["walk"][0],
                "car": direction.times["car"][0],
                "wtf": direction.times["walk"][1],
                "ctf": direction.times["car"][1],
                "cl": bool(attrs.get("closable") or False),
                "st": _is_steps(attrs),
                "g": wkb,
            }
        )
    _insert(
        db,
        "INSERT INTO hb_edge VALUES (:c, :k, :a, :b, :l, :w, :car, :wtf, :ctf, :cl, :st, "
        f"{_geom_sql(e_srid, hub)})",
        rows,
    )
    if not has_direction:
        out.checks.append(check("hub.base.no_direction", "info"))
    for mode, count in one_way.items():
        if count:
            out.checks.append(check("hub.base.one_way", "info", mode=mode, count=count))
    db.execute(
        text(
            "DELETE FROM hb_node n WHERE NOT EXISTS "
            "(SELECT 1 FROM hb_unit u WHERE ST_Intersects(u.geom, n.geom))"
        )
    )
    dropped = db.execute(
        text(
            "DELETE FROM hb_edge e WHERE NOT (e.a IN (SELECT code FROM hb_node) "
            "AND e.b IN (SELECT code FROM hb_node)) RETURNING 1"
        )
    ).all()
    if dropped:
        out.checks.append(check("hub.base.edges_outside", "info", count=len(dropped)))
    corrected, correction_checks = apply_corrections(db)  # approved in the hub (#188)
    out.checks.extend(correction_checks)
    for (code,) in db.execute(
        text(
            # An edge carries at least one mode; a mode with no time either way does not use it
            # (a footpath or a flight of steps has no car times; #91).
            "SELECT coalesce(code, key) FROM hb_edge WHERE len IS NULL OR len < 0 "
            "OR (walk IS NULL AND walk_tf IS NULL AND car IS NULL AND car_tf IS NULL) "
            "OR walk < 0 OR car < 0 OR walk_tf < 0 OR car_tf < 0 ORDER BY 1"
        )
    ):
        out.checks.append(check("hub.base.edge_values", "error", id=code))
    if n_srid != hub:
        out.checks.append(
            check(
                "hub.base.reprojected",
                "info",
                source=sources.network["name"],
                source_crs=f"EPSG:{n_srid}",
                crs=f"EPSG:{hub}",
            )
        )
    ctx.progress(0.6)

    # 5. Unit nodes and connectivity.
    nearest = int(
        db.execute(text("SELECT count(*) FROM hb_unit WHERE centroid IS NULL")).scalar_one()
    )
    db.execute(
        text(
            "UPDATE hb_unit u SET centroid = (SELECT n.code FROM hb_node n "
            "ORDER BY n.geom <-> ST_PointOnSurface(u.geom) LIMIT 1) WHERE u.centroid IS NULL"
        )
    )
    if nearest:
        out.checks.append(check("hub.base.centroid_rule", "info", count=nearest))
    for (code,) in db.execute(
        text(
            "SELECT coalesce(code, key) FROM hb_unit WHERE centroid IS NULL "
            "OR centroid NOT IN (SELECT code FROM hb_node) ORDER BY 1"
        )
    ):
        out.checks.append(check("hub.base.unit_without_node", "error", id=code))
    # 5a. Origins of the units (R13a, OQ-51), as the source gives them.
    origins: list[OriginRow] = []
    if sources.origins is not None:
        origins = _origins(db, settings, sources.origins, sources.network, hub, split, out)
    out.checks.extend(_connectivity(db, origins))
    ctx.progress(0.7)

    if out.errors:
        return out

    # 6. Upsert into the curated store, assigning stable ids.
    today = datetime.now(UTC).date()
    upsert = _Upsert(db, today, out, origins=sources.origins is not None)
    quality = {
        "municipalities": str(sources.boundaries["quality"]),
        "spatial_units": str(sources.spatial_units["quality"]),
        "network": str(sources.network["quality"]),
        "population": str(sources.population["quality"]),
    }
    for code, name, geom_hex in db.execute(
        text("SELECT code, name, ST_AsEWKB(geom) FROM hb_mun WHERE code = ANY(:sel) ORDER BY code"),
        {"sel": selected},
    ):
        upsert.feature(
            "municipalities",
            code,
            code,
            {"municipality_id": code, "name": name},
            bytes(geom_hex),
            quality["municipalities"],
        )
        ensure_municipality(db, code, name)
    unit_ids: dict[str, str] = {}
    unit_mun: dict[str, str] = {}
    for code, key, name, mun, centroid, geom in db.execute(
        text(
            "SELECT code, key, name, mun, centroid, ST_AsEWKB(geom) FROM hb_unit "
            "ORDER BY coalesce(code, key)"
        )
    ):
        fid = code or upsert.assigned("spatial_units", key, "HU")
        unit_ids[code or key] = fid
        props = {
            "unit_id": fid,
            "name": name,
            "centroid_node_id": centroid,
            "population": population.get(code or key, {}),
            "_source_key": key,
            "_by_settlements": (code or key) in split.by_settlements,
        }
        if (code or key) in totals:  # all residents (OQ-6); absent when the source lacks them
            props[TOTAL_POPULATION] = totals[code or key]
        unit_quality = quality["spatial_units"]
        # Residents shared by residential area are an estimate (OQ-58, limitation).
        if quality["population"] == "estimated" or (code or key) in split.estimated:
            unit_quality = "estimated"
        upsert.feature("spatial_units", fid, mun, props, bytes(geom), unit_quality)
        unit_mun[fid] = str(mun)
    if sources.origins is not None:
        _store_origins(db, upsert, origins, unit_mun, sources.origins, hub)
    ctx.progress(0.8)
    node_mun = {
        str(code): (str(mun), str(unit) if unit else None)
        for code, mun, unit in db.execute(
            text(
                "SELECT n.code, coalesce((SELECT m.code FROM hb_mun m WHERE m.code = ANY(:sel) "
                "AND ST_Covers(m.geom, n.geom) ORDER BY m.code LIMIT 1), "
                "(SELECT u.mun FROM hb_unit u "
                "WHERE ST_Intersects(u.geom, n.geom) ORDER BY u.mun LIMIT 1)), "
                "(SELECT coalesce(u.code, u.key) FROM hb_unit u "
                "WHERE ST_Intersects(u.geom, n.geom) "
                "ORDER BY 1 LIMIT 1) FROM hb_node n"
            ),
            {"sel": selected},
        )
    }
    for code, kind, elevation, geom in db.execute(
        text("SELECT code, kind, elevation, ST_AsEWKB(geom) FROM hb_node ORDER BY code")
    ):
        mun, unit = node_mun[str(code)]
        props = {
            "node_id": code,
            "kind": kind,
            "unit_id": unit_ids.get(unit or "", unit),
            "elevation_m": _float(elevation),
        }
        upsert.feature("network_nodes", code, mun, props, bytes(geom), quality["network"])
    node_elevation: dict[str, float | None] = {
        str(c): e for c, e in db.execute(text("SELECT code, elevation FROM hb_node"))
    }
    edges = db.execute(
        text(
            "SELECT code, key, a, b, len, walk, car, walk_tf, car_tf, closable, steps, "
            "ST_AsEWKB(geom) FROM hb_edge ORDER BY coalesce(code, key)"
        )
    ).all()
    steps = sum(1 for e in edges if e[10])
    # OpenStreetMap often lacks flights of steps: say how many were found, also none (#91).
    out.checks.append(check("hub.base.steps", "info", count=steps))
    if missing := sum(1 for e in node_elevation.values() if e is None):
        out.checks.append(check("hub.base.no_elevation", "info", count=missing))
    twice: list[str] = []
    for code, key, a, b, length, walk, car, walk_tf, car_tf, closable, is_steps, geom in edges:
        ea, eb = node_elevation.get(str(a)), node_elevation.get(str(b))
        # Slope in % from → to (to → from: the same with the other sign), from the elevation of
        # the two ends; empty without both (R13, OQ-36; a DEM along the edge follows with #105).
        slope = (
            round(100 * (eb - ea) / float(length), 3)
            if ea is not None and eb is not None and length
            else None
        )
        fid = code or upsert.assigned("network_edges", key, "HE")
        if slope_may_count_twice(slope, _float(walk), _float(walk_tf)):
            twice.append(str(fid))
        props = {
            "edge_id": fid,
            "from_node_id": a,
            "to_node_id": b,
            "length_m": float(length),
            # From → to and to → from per mode; None: not passable that way (ADR 0024).
            "travel_time_walk_min": _float(walk),
            "travel_time_car_min": _float(car),
            "travel_time_walk_tf_min": _float(walk_tf),
            "travel_time_car_tf_min": _float(car_tf),
            "closable": bool(closable),
            "steps": bool(is_steps),
            "slope_pct": slope,
            "_source_key": key,
        }
        if fid in corrected:
            props["_corrected"] = corrected[fid]
        upsert.feature(
            "network_edges", fid, node_mun[str(a)][0], props, bytes(geom), quality["network"]
        )
    if twice:
        # Walking times are for flat ground: the model adds the slope (OQ-36, #93).
        named = ", ".join(twice[:_EDGES_NAMED]) + (", …" if len(twice) > _EDGES_NAMED else "")
        out.checks.append(check("hub.base.slope_twice", "warning", count=len(twice), edges=named))
    ctx.progress(0.9)

    # 7. Close what disappeared from the source within the selected municipalities. The network
    # was read around the kept units only, so a node or edge beyond them is not judged: the base
    # step of another municipality loaded it, and a buffer may need it (DP-003 step 7; #385).
    read = {
        layer: f"AND geom && (SELECT ST_SetSRID(ST_Extent(geom)::geometry, {hub}) FROM hb_unit) "
        for layer in ("network_nodes", "network_edges")
    }
    seen: dict[str, set[str]] = {
        "municipalities": set(selected)
        | {str(r[0]) for r in db.execute(text("SELECT code FROM hb_mun"))},
        "spatial_units": seen_units,
        "network_nodes": seen_nodes,
        "network_edges": seen_edges,
    }
    for layer, ids in seen.items():
        for fid, mun, props in db.execute(
            text(
                "SELECT feature_id, municipality_id, properties FROM hub_features WHERE layer = :l "
                f"{read.get(layer, '')}AND municipality_id = ANY(:sel) AND valid_to IS NULL"
            ),
            {"l": layer, "sel": selected},
        ):
            if fid not in ids and props.get("_source_key") not in ids:
                db.execute(
                    text(
                        "UPDATE hub_features SET valid_to = :d, updated_at = now() "
                        "WHERE layer = :l AND feature_id = :f"
                    ),
                    {"d": today, "l": layer, "f": fid},
                )
                out.layers[layer]["closed"].append(fid)
                if props.get("_corrected"):  # gone, or redrawn without a code to know it by
                    out.checks.append(check("hub.base.correction_closed", "warning", id=fid))
                out.affected.add(str(mun))
    if sources.origins is not None:
        _close_origins(db, out, {o.id for o in origins}, set(unit_mun), today)
    if relinked := _relink_facilities(db, out):
        out.checks.append(check("hub.base.facilities_relinked", "info", count=relinked))
    out.checks.extend(_far_nodes(db))
    # 8. The stored population equals the source rows read for the same units.
    for mun, expected in sorted(population_totals(population, unit_codes).items()):
        stored = int(
            db.execute(
                text(
                    "SELECT coalesce(sum(v::int), 0) FROM hub_features f, "
                    "jsonb_each_text(f.properties->'population') AS p(k, v) "
                    "WHERE f.layer = 'spatial_units' AND f.municipality_id = :m "
                    "AND f.valid_to IS NULL AND f.feature_id = ANY(:units)"
                ),
                {"m": mun, "units": [u for u, m in unit_codes.items() if m == mun]},
            ).scalar_one()
        )
        if stored != expected:
            out.checks.append(
                check(
                    "hub.base.population_mismatch",
                    "error",
                    municipality=mun,
                    stored=stored,
                    source=expected,
                )
            )
    ctx.progress(0.98)
    return out


def _select_units(db: Session, rule: str, core: str, selected: list[str], distance: float) -> None:
    """Keep the units of the selected municipalities (or within ``distance`` of the core)."""
    if rule == "distance":
        db.execute(
            text(
                "DELETE FROM hb_unit u WHERE NOT (u.mun = :core OR (u.mun = ANY(:sel) AND "
                "ST_DWithin(u.geom, (SELECT geom FROM hb_mun WHERE code = :core), :d)))"
            ),
            {"core": core, "sel": selected, "d": distance},
        )
    else:
        db.execute(text("DELETE FROM hb_unit WHERE NOT (mun = ANY(:sel))"), {"sel": selected})


def _add_municipalities(
    db: Session, path: Path, table: str, srid: int, hub: int, out: BaseOutcome
) -> None:
    """Add to ``hb_mun`` the municipalities that the units of ``hb_unit`` touch.

    They decide where a unit is split, also when they lie outside the selected area, so a
    neighbour's onboarding finds the same parts.
    """
    if not db.execute(text("SELECT EXISTS (SELECT 1 FROM hb_unit)")).scalar_one():
        return
    known = {str(r[0]) for r in db.execute(text("SELECT code FROM hb_mun"))}
    box = _bbox(db, "(SELECT ST_Collect(geom) FROM hb_unit)", srid, {})
    rows = []
    for attrs, wkb in _stream_gpkg(path, table, box):
        code = str(attrs.get("municipality_code") or "").strip()
        if code and code not in known and wkb is not None:
            rows.append({"c": code, "n": str(attrs.get("name") or code), "g": wkb})
    if rows:
        _insert(db, f"INSERT INTO hb_mun VALUES (:c, :n, {_geom_sql(srid, hub)}, NULL)", rows)
        db.execute(text("UPDATE hb_mun SET valid = ST_IsValid(geom) WHERE valid IS NULL"))
        for (code,) in db.execute(
            text("SELECT code FROM hb_mun WHERE NOT valid AND code = ANY(:c) ORDER BY code"),
            {"c": [r["c"] for r in rows]},
        ):
            out.checks.append(
                check("hub.base.invalid_geometry", "error", layer="municipalities", id=code)
            )


def _load_settlements(
    db: Session, settings: Settings, source: Mapping[str, Any], hub: int, out: BaseOutcome
) -> bool:
    """Load the settlements and building blocks near the crossed units; say if there are blocks."""
    path = source_path(settings, source)
    tables = source["details"]["tables"]
    names = list(tables)
    has_blocks = False
    for name in names:
        column = "block_code" if "block_code" in tables[name]["columns"] else "settlement_code"
        target = "hb_block" if column == "block_code" else "hb_settlement"
        has_blocks = has_blocks or column == "block_code"
        table, srid = _table(source, names.index(name))
        db.execute(
            text(
                f"CREATE TEMP TABLE {target} (code text, settlement text, geom geometry) "
                "ON COMMIT DROP"
            )
        )
        box = _bbox(db, "(SELECT ST_Collect(geom) FROM hb_cross)", srid, {})
        rows = []
        for attrs, wkb in _stream_gpkg(path, table, box):
            code = str(attrs.get(column) or "").strip()
            if wkb is None:
                continue
            if not code:
                out.checks.append(check("hub.base.settlement_without_code", "error", layer=name))
                continue
            settlement = str(attrs.get("settlement_code") or "").strip()
            rows.append({"c": code, "s": settlement, "g": wkb})
        _insert(db, f"INSERT INTO {target} VALUES (:c, :s, {_geom_sql(srid, hub)})", rows)
        for (code,) in db.execute(
            text(f"SELECT DISTINCT code FROM {target} WHERE NOT ST_IsValid(geom) ORDER BY code")
        ):
            out.checks.append(check("hub.base.invalid_geometry", "error", layer=name, id=code))
        if srid != hub:
            out.checks.append(
                check(
                    "hub.base.reprojected",
                    "info",
                    source=source["name"],
                    source_crs=f"EPSG:{srid}",
                    crs=f"EPSG:{hub}",
                )
            )
    return has_blocks


def _origins(
    db: Session,
    settings: Settings,
    source: Mapping[str, Any],
    network: Mapping[str, Any],
    hub: int,
    split: SplitResult,
    out: BaseOutcome,
) -> list[OriginRow]:
    """Read and check the origins of the units in ``hb_unit`` (DP-003 step 6a).

    The source is read row by row and its rows are chosen by ``unit_id``, not by position, so an
    origin drawn in the wrong place is not lost silently.
    """
    keys = [(code, key) for code, key in db.execute(text("SELECT code, key FROM hb_unit"))]
    # A unit without a code has a hub id, known only once an earlier base step has given it.
    assigned = {
        str(k): str(f)
        for k, f in db.execute(
            text(
                "SELECT properties->>'_source_key', feature_id FROM hub_features "
                "WHERE layer = 'spatial_units' AND properties->>'_source_key' = ANY(:k)"
            ),
            {"k": [key for code, key in keys if not code]},
        )
    }
    table, srid = _table(source)
    origins, checks = read_origins(
        _stream_gpkg(source_path(settings, source), table, None),
        [str(code or assigned.get(key, key)) for code, key in keys],
        split.parts,
    )
    out.checks.extend(checks)
    if srid != hub:
        out.checks.append(
            check(
                "hub.base.reprojected",
                "info",
                source=source["name"],
                source_crs=f"EPSG:{srid}",
                crs=f"EPSG:{hub}",
            )
        )
    known = {
        str(r[0])
        for r in db.execute(
            text(
                "SELECT code FROM hb_node UNION SELECT feature_id FROM hub_features "
                "WHERE layer = 'network_nodes' AND valid_to IS NULL AND feature_id = ANY(:n)"
            ),
            {"n": sorted({o.node for o in origins})},
        )
    }
    if elsewhere := [o for o in origins if o.node not in known]:
        # Not read with this area: in the network source farther away, or in no network at all.
        wanted = {o.node for o in elsewhere}
        (n_table, _), _ = _network_tables(network)
        in_source = {
            code
            for attrs, _ in _stream_gpkg(source_path(settings, network), n_table, None)
            if (code := str(attrs.get("node_code") or "").strip()) in wanted
        }
        for o in elsewhere:
            if o.node not in in_source:
                out.checks.append(
                    check(
                        "hub.base.origin_node_unknown",
                        "error",
                        id=o.id,
                        unit=o.unit,
                        node=o.node or "-",
                    )
                )
        if far := [o.id for o in elsewhere if o.node in in_source]:
            out.checks.append(
                check(
                    "hub.base.origin_node_outside",
                    "warning",
                    count=len(far),
                    origins=", ".join(far),
                )
            )
    return origins


def _store_origins(
    db: Session,
    upsert: _Upsert,
    origins: Collection[OriginRow],
    municipalities: Mapping[str, str],
    source: Mapping[str, Any],
    hub: int,
) -> None:
    """Store the origins with the municipality of their unit."""
    _, srid = _table(source)
    to_hub = text(f"SELECT ST_AsEWKB({_geom_sql(srid, hub)})")
    for o in origins:
        props = {
            "origin_id": o.id,
            "unit_id": o.unit,
            "name": o.name,
            "node_id": o.node,
            "population_share": o.share,
        }
        geom = bytes(db.execute(to_hub, {"g": o.wkb}).scalar_one())
        upsert.feature("origins", o.id, municipalities[o.unit], props, geom, str(source["quality"]))


def _close_origins(
    db: Session, out: BaseOutcome, kept: Collection[str], units: Collection[str], today: date
) -> None:
    """Close the origins of the area's units, and of its closed units, that are not in ``kept``."""
    for fid, mun in db.execute(
        text(
            "UPDATE hub_features SET valid_to = :d, updated_at = now() "
            "WHERE layer = 'origins' AND valid_to IS NULL AND feature_id <> ALL(:kept) "
            "AND properties->>'unit_id' = ANY(:units) RETURNING feature_id, municipality_id"
        ),
        {
            "d": today,
            "kept": sorted(kept),
            "units": sorted({*units, *out.layers["spatial_units"]["closed"]}),
        },
    ).all():
        out.layers["origins"]["closed"].append(str(fid))
        out.affected.add(str(mun))
    out.layers["origins"]["closed"].sort()


def _relink_facilities(db: Session, out: BaseOutcome) -> int:
    """Move the open facilities of closed units to the open unit that now covers them."""
    moved = db.execute(
        text(
            "UPDATE hub_features f SET updated_at = now(), "
            "properties = f.properties || jsonb_build_object('unit_id', n.unit) "
            "FROM (SELECT p.feature_id, (SELECT u.feature_id FROM hub_features u "
            "WHERE u.layer = 'spatial_units' AND u.valid_to IS NULL "
            "AND ST_Covers(u.geom, p.geom) "
            "ORDER BY (u.municipality_id = p.municipality_id) DESC, u.feature_id LIMIT 1) AS unit "
            "FROM hub_features p WHERE p.layer = 'facilities' AND p.valid_to IS NULL "
            "AND p.properties->>'unit_id' = ANY(:closed)) n "
            "WHERE f.layer = 'facilities' AND f.feature_id = n.feature_id AND n.unit IS NOT NULL "
            "RETURNING f.municipality_id"
        ),
        {"closed": out.layers["spatial_units"]["closed"]},
    ).all()
    out.affected.update(str(m) for (m,) in moved)
    return len(moved)


NODE_TOLERANCE_M = 0.01
"""Two nodes this close to equally far are both the nearest: an import finds the node with the
coordinates of the file and stores them to the millimetre."""


def _far_nodes(db: Session) -> list[Check]:
    """List the open facilities of the area whose node is no longer their nearest open one (#399).

    An import links a facility to the nearest open node of that day; a base step can open, add or
    close nodes later. The area is the box around the units of this step, around which the network
    was read. The facilities are not changed: only an import changes them (DP-004).
    """
    return [
        check(
            "hub.base.facility_far_node",
            "warning",
            id=str(fid),
            municipality=str(municipality),
            node=str(node),
            distance_m=round(distance),
            nearest=str(nearest),
            nearest_m=round(nearest_distance),
        )
        for fid, municipality, node, distance, nearest, nearest_distance in db.execute(
            text(
                "SELECT f.feature_id, f.municipality_id, o.feature_id, "
                "ST_Distance(f.geom, o.geom), n.feature_id, n.distance "
                "FROM hub_features f "
                "JOIN hub_features o ON o.layer = 'network_nodes' "
                "AND o.feature_id = f.properties->>'node_id' "
                "CROSS JOIN LATERAL (SELECT c.feature_id, ST_Distance(f.geom, c.geom) AS distance "
                "FROM hub_features c WHERE c.layer = 'network_nodes' AND c.valid_to IS NULL "
                "ORDER BY c.geom <-> f.geom LIMIT 1) n "
                "WHERE f.layer = 'facilities' AND f.valid_to IS NULL AND f.geom && "
                "(SELECT ST_SetSRID(ST_Extent(geom)::geometry, ST_SRID(f.geom)) FROM hb_unit) "
                "AND o.feature_id <> n.feature_id AND (o.valid_to IS NOT NULL "
                "OR ST_Distance(f.geom, o.geom) > n.distance + :tolerance) "
                "ORDER BY f.municipality_id, f.feature_id"
            ),
            {"tolerance": NODE_TOLERANCE_M},
        )
    ]


def population_totals(
    population: Mapping[str, Mapping[str, int]], units: Mapping[str, str]
) -> dict[str, int]:
    """Return the population total per municipality (all groups summed per unit row)."""
    totals: dict[str, int] = defaultdict(int)
    for unit, mun in units.items():
        totals[mun] += sum(population.get(unit, {}).values())
    return dict(totals)


class _Upsert:
    """Insert or update curated features; record added, changed and unchanged ids."""

    def __init__(
        self, db: Session, today: date, out: BaseOutcome, *, origins: bool = False
    ) -> None:
        self.db = db
        self.today = today
        self.out = out
        layers = ["municipalities", "spatial_units", "network_nodes", "network_edges"]
        for layer in [*layers, "origins"] if origins else layers:
            out.layers[layer] = {"added": [], "changed": [], "closed": [], "unchanged": 0}

    def assigned(self, layer: str, key: str, prefix: str) -> str:
        """Return the hub id of a feature without a code, found by its geometry hash."""
        existing = self.db.execute(
            text(
                "SELECT feature_id FROM hub_features WHERE layer = :l "
                "AND properties->>'_source_key' = :k"
            ),
            {"l": layer, "k": key},
        ).scalar_one_or_none()
        if existing is not None:
            return str(existing)
        n = int(self.db.execute(text("SELECT nextval('hub_feature_id_seq')")).scalar_one())
        return f"{prefix}-{n:06d}"

    def feature(
        self,
        layer: str,
        fid: str,
        municipality: str,
        props: dict[str, Any],
        geom: bytes,
        quality: str,
    ) -> None:
        """Insert ``fid`` or update it when its data changed."""
        row = self.db.execute(
            text(
                "SELECT properties, municipality_id, quality, valid_to, "
                "ST_AsEWKB(geom) = :g AS same_geom "
                "FROM hub_features WHERE layer = :l AND feature_id = :f FOR UPDATE"
            ),
            {"l": layer, "f": fid, "g": geom},
        ).one_or_none()
        stats = self.out.layers[layer]
        if row is None:
            self.db.execute(
                text(
                    "INSERT INTO hub_features (layer, feature_id, municipality_id, properties, "
                    "geom, quality, processing_note, valid_from) VALUES (:l, :f, :m, "
                    "CAST(:p AS jsonb), ST_GeomFromEWKB(:g), :q, :n, :d)"
                ),
                {
                    "l": layer,
                    "f": fid,
                    "m": municipality,
                    "p": jsonb(props),
                    "g": geom,
                    "q": quality,
                    "n": BASE_NOTE,
                    "d": self.today,
                },
            )
            stats["added"].append(fid)
            self.out.affected.add(municipality)
            return
        same = (
            _public(row.properties) == _public(json.loads(jsonb(props)))
            and bool(row.properties.get("_by_settlements")) == bool(props.get("_by_settlements"))
            and row.properties.get("_corrected") == props.get("_corrected")
            and row.municipality_id == municipality
            and row.quality == quality
            and row.valid_to is None
            and row.same_geom
        )
        if same:
            stats["unchanged"] += 1
            return
        self.db.execute(
            text(
                "UPDATE hub_features SET properties = CAST(:p AS jsonb), municipality_id = :m, "
                "geom = ST_GeomFromEWKB(:g), quality = :q, valid_to = NULL, updated_at = now() "
                "WHERE layer = :l AND feature_id = :f"
            ),
            {"l": layer, "f": fid, "m": municipality, "p": jsonb(props), "g": geom, "q": quality},
        )
        stats["changed"].append(fid)
        self.out.affected.add(municipality)


def _public(props: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in props.items() if not k.startswith("_")}


def _float(value: object) -> float | None:
    return None if value is None else float(str(value))


def _optional_float(value: object) -> float | None:
    """A number, or ``None`` for an absent or empty value; refuses anything else."""
    if value is None or str(value).strip() == "":
        return None
    number = float(str(value))
    if not math.isfinite(number):
        raise ValueError(value)
    return number


_EDGES_NAMED = 10
"""Edges named in one check; the rest are counted."""
_TRUE = frozenset({"1", "true", "yes"})


def _is_steps(attrs: Mapping[str, Any]) -> bool:
    """Whether a source edge is a flight of steps (#91; OQ-36).

    A true ``steps`` column, or the OpenStreetMap tag ``highway=steps``.
    """
    if str(attrs.get("steps") or "").strip().lower() in _TRUE:
        return True
    return str(attrs.get("highway") or "").strip().lower() == "steps"


def _connectivity(db: Session, origins: Collection[OriginRow] = ()) -> list[Check]:
    """Check the strongly connected components per mode of the edges and units read (ADR 0024).

    With origins (OQ-51), those on another node than their unit's are checked too.
    """
    edges = [
        network_edge(
            str(code or key),
            str(a),
            str(b),
            {
                "walk": (_float(walk), _float(walk_tf)),
                "car": (_float(car), _float(car_tf)),
            },
        )
        for code, key, a, b, walk, car, walk_tf, car_tf in db.execute(
            text("SELECT code, key, a, b, walk, car, walk_tf, car_tf FROM hb_edge")
        )
    ]
    units = {
        str(code): str(node)
        for code, node in db.execute(
            text("SELECT coalesce(code, key), centroid FROM hb_unit WHERE centroid IS NOT NULL")
        )
    }
    return connectivity_checks(
        edges, with_origins(units, {o.id: (o.unit, o.node) for o in origins})
    )


def _csv_rows(
    settings: Settings, source: Mapping[str, Any]
) -> Iterator[tuple[int, dict[str, str]]]:
    """Yield ``(line, row)`` of a registered CSV source, streamed."""
    with source_path(settings, source).open("rb") as raw:
        text_stream = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        reader = csv.DictReader(text_stream)
        for n, row in enumerate(reader, start=2):
            yield n, {k.strip(): (v or "").strip() for k, v in row.items() if k}


def _catalogue(settings: Settings, source: dict[str, Any], key: str) -> set[str]:
    return {row[key] for _, row in _csv_rows(settings, source) if row.get(key)}


_INT = re.compile(r"^\d+$")


def _population(
    settings: Settings,
    source: dict[str, Any],
    units: Collection[str],
    groups: set[str],
) -> tuple[dict[str, PlaceRows], list[Check]]:
    """Read the population rows of ``units`` (streamed) and check them.

    A row gives the residents of a unit, or of one of its settlements (``settlement_code``) or
    building blocks (``block_code``): a group is given at one of these levels, never at two.
    """
    checks: list[Check] = []
    values: dict[str, PlaceRows] = defaultdict(lambda: defaultdict(dict))
    for line, row in _csv_rows(settings, source):
        unit = row.get("unit_code", "")
        if unit not in units:
            continue
        group, value = row.get("group_id", ""), row.get("population", "")
        place = (row.get("settlement_code", ""), row.get("block_code", ""))
        if group not in groups:
            checks.append(
                check("hub.base.population_unknown_group", "error", line=line, group=group)
            )
            continue
        if not _INT.match(value):
            checks.append(check("hub.base.population_not_count", "error", line=line, value=value))
            continue
        if place[1] and not place[0]:
            checks.append(
                check("hub.base.population_block_alone", "error", line=line, block=place[1])
            )
            continue
        if group in values[unit][place]:
            checks.append(
                check(
                    "hub.base.population_duplicate",
                    "error",
                    unit="/".join(p for p in (unit, *place) if p),
                    group=group,
                )
            )
            continue
        values[unit][place][group] = int(value)
    for unit, places in sorted(values.items()):
        for (settlement, block), counts in sorted(places.items()):
            above = [WHOLE] if settlement else []
            if block:
                above.append((settlement, ""))
            for group in sorted(counts):
                if any(group in places.get(p, {}) for p in above):
                    checks.append(
                        check(
                            "hub.base.population_two_levels",
                            "error",
                            unit=unit,
                            place=block or settlement,
                            group=group,
                        )
                    )
    return {u: {p: dict(v) for p, v in places.items()} for u, places in values.items()}, checks


def _total_population(
    values: Mapping[str, object],
    units: Collection[str],
    population: Mapping[str, Mapping[str, int]],
) -> tuple[dict[str, int], list[Check]]:
    """Read all residents of ``units`` as the spatial units source gives them (OQ-6; Spec 01 R5).

    Args:
        values: The source's value per unit code or geometry key; ``None`` or empty: not given.
        units: The units of the area.
        population: Residents per group of each unit.

    Returns:
        The number per unit that has one, and an error for each that is not a whole number or is
        smaller than one of the unit's groups.
    """
    totals: dict[str, int] = {}
    checks: list[Check] = []
    for unit in sorted(units):
        value = values.get(unit)
        try:
            number = _optional_float(value)
        except (TypeError, ValueError):
            number = -1.0
        if number is None:
            continue
        if number < 0 or not number.is_integer():
            checks.append(check("hub.base.total_population_value", "error", id=unit, value=value))
        elif larger := groups_above(int(number), population.get(unit, {})):
            checks.append(
                check(
                    "hub.base.total_population_small",
                    "error",
                    id=unit,
                    total=int(number),
                    groups=", ".join(larger),
                )
            )
        else:
            totals[unit] = int(number)
    return totals, checks


def _population_summary(
    population: Mapping[str, Mapping[str, int]], units: Mapping[str, str], groups: set[str]
) -> list[Check]:
    """Report units missing a group and the total per municipality."""
    checks: list[Check] = []
    for unit, _ in sorted(units.items()):
        missing = sorted(groups - set(population.get(unit, {})))
        if missing:
            checks.append(
                check(
                    "hub.base.population_missing", "warning", unit=unit, groups=", ".join(missing)
                )
            )
    for mun, people in sorted(population_totals(population, units).items()):
        checks.append(check("hub.base.population_total", "info", municipality=mun, total=people))
    return checks
