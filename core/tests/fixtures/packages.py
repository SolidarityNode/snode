"""Read a synthetic demo data package (``data/synthetic/packages/``) into a StudyArea, for tests.

Standard library only (``sqlite3`` reads the attribute columns of ``layers.gpkg``; of the
geometries only the positions of the network nodes are needed); mirrors what the backend loads
from the database. Closed facilities (``valid_to`` on or before the package date) are left out, as
the backend does. The Paper 1 inputs (parameter set, all-residents population, capacity fields)
are filled too.
"""

from __future__ import annotations

import csv
import json
import sqlite3
import struct
from pathlib import Path
from typing import Any

from solidaritynode_core.model import (
    CapacityInputs,
    Facility,
    FacilityId,
    GroupId,
    HandCheck,
    NetworkEdge,
    Origin,
    Paper1Inputs,
    PopulationGroup,
    Service,
    ServiceId,
    ServiceUnit,
    SpatialUnit,
    StudyArea,
    TransportMode,
    UnitId,
)
from solidaritynode_core.model.opening_hours import WEEKDAYS, parse_opening_hours

PACKAGES = Path(__file__).resolve().parents[3] / "data" / "synthetic" / "packages"


def _features(pkg: Path, layer: str) -> list[dict[str, Any]]:
    with sqlite3.connect(f"file:{pkg / 'layers.gpkg'}?mode=ro", uri=True) as db:
        cursor = db.execute(f"SELECT * FROM {layer} ORDER BY fid")
        names = [c[0] for c in cursor.description]
        rows = cursor.fetchall()
    return [
        {k: v for k, v in zip(names, row, strict=True) if k not in ("fid", "geom")} for row in rows
    ]


def _node_positions(pkg: Path) -> dict[str, tuple[float, float]]:
    """``node_id`` → ``(x, y)``: a point's little-endian WKB ends with its two coordinates."""
    with sqlite3.connect(f"file:{pkg / 'layers.gpkg'}?mode=ro", uri=True) as db:
        rows = db.execute("SELECT node_id, geom FROM network_nodes").fetchall()
    return {node: struct.unpack("<2d", geom[-16:]) for node, geom in rows}


def _rows(pkg: Path, name: str) -> list[dict[str, str]]:
    with (pkg / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load(version: str) -> StudyArea:
    pkg = PACKAGES / f"demo-{version}"
    manifest = json.loads((pkg / "manifest.json").read_text("utf-8"))
    created = manifest["created"]
    population: dict[str, dict[GroupId, float]] = {}
    for row in _rows(pkg, "tables/population.csv"):
        population.setdefault(row["unit_id"], {})[GroupId(row["group_id"])] = float(
            row["population"]
        )
    units = _features(pkg, "spatial_units")
    capacity: dict[str, dict[ServiceId, CapacityInputs]] = {}
    for row in _rows(pkg, "tables/facility_services.csv"):
        hours = parse_opening_hours(row["opening_hours"]) if row.get("opening_hours") else None
        capacity.setdefault(row["facility_id"], {})[ServiceId(row["service_id"])] = CapacityInputs(
            float(row["places"]),
            float(row["staff"]),
            float(row["throughput"]),
            staff_hours=float(row["staff_hours_week"]) if row.get("staff_hours_week") else None,
            opening_hours=sum(hours.minutes_open(d) for d in WEEKDAYS) / 60 if hours else None,
        )
    facilities = [
        f for f in _features(pkg, "facilities") if f["valid_to"] is None or f["valid_to"] > created
    ]
    nodes = _features(pkg, "network_nodes")
    open_ids = {f["facility_id"] for f in facilities}
    paper1 = Paper1Inputs(
        parameter_set_version=f"{manifest['package_id']} {manifest['version']}+local.0",
        parameter_rows=tuple(_rows(pkg, "parameters/values.csv")),
        service_rows=tuple(_rows(pkg, "parameters/services.csv")),
        facility_service_rows=tuple(
            r for r in _rows(pkg, "tables/facility_services.csv") if r["facility_id"] in open_ids
        ),
        total_population={
            UnitId(r["unit_id"]): float(r["population"])
            for r in _rows(pkg, "tables/total_population.csv")
        },
        unit_municipality={UnitId(u["unit_id"]): u["municipality_id"] for u in units},
        # Zone types for traffic and parking (OQ-53, OQ-54; #208, #204).
        unit_zone={UnitId(u["unit_id"]): u["zone_type"] for u in units if u.get("zone_type")},
        facility_zone={
            FacilityId(f["facility_id"]): f["zone_type"] for f in facilities if f.get("zone_type")
        },
    )
    return StudyArea(
        package_id=manifest["package_id"],
        package_version=manifest["version"],
        units=tuple(
            SpatialUnit(UnitId(u["unit_id"]), population_by_group=population[u["unit_id"]])
            for u in units
        ),
        unit_roles={UnitId(u["unit_id"]): u["role"] for u in units},
        unit_nodes={UnitId(u["unit_id"]): u["centroid_node_id"] for u in units},
        groups=tuple(
            PopulationGroup(GroupId(g["group_id"]), g["name"], g["definition_rule"])
            for g in _rows(pkg, "tables/groups.csv")
        ),
        services=tuple(
            Service(ServiceId(s["service_id"]), s["name"], ServiceUnit(s["service_unit"]))
            for s in _rows(pkg, "tables/services.csv")
        ),
        facilities=tuple(
            Facility(
                FacilityId(f["facility_id"]),
                f["name"],
                f["facility_type"],
                frozenset(capacity.get(f["facility_id"], {})),
                capacity=capacity.get(f["facility_id"], {}),
            )
            for f in facilities
        ),
        facility_nodes={FacilityId(f["facility_id"]): f["node_id"] for f in facilities},
        facility_units={FacilityId(f["facility_id"]): UnitId(f["unit_id"]) for f in facilities},
        node_units={n["node_id"]: UnitId(n["unit_id"]) for n in nodes},
        node_elevations={
            n["node_id"]: n["elevation_m"] for n in nodes if n["elevation_m"] is not None
        },
        node_positions=_node_positions(pkg),
        edges=tuple(
            NetworkEdge(
                e["edge_id"],
                e["from_node_id"],
                e["to_node_id"],
                {
                    mode: e[f"travel_time_{mode.value}_min"]
                    for mode in (TransportMode.WALK, TransportMode.CAR)
                    if e[f"travel_time_{mode.value}_min"] is not None
                },
                bool(e["closable"]),  # BOOLEAN is stored as 0/1 in a GeoPackage
                {  # ADR 0024: empty to → from = not passable that way
                    mode: e[f"travel_time_{mode.value}_tf_min"]
                    for mode in (TransportMode.WALK, TransportMode.CAR)
                    if f"travel_time_{mode.value}_tf_min" in e
                },
                e.get("length_m") or None,
                e.get("zone_type") or None,
                e.get("slope_pct"),
            )
            for e in _features(pkg, "network_edges")
        ),
        hand_checks=tuple(
            HandCheck(
                frozenset(filter(None, r["closed_edges"].split(";"))),
                TransportMode(r["mode"]),
                UnitId(r["unit_id"]),
                FacilityId(r["facility_id"]),
                float(r["travel_time_min"]),
                r.get("direction") or "to_facility",  # type: ignore[arg-type]
            )
            for r in _rows(pkg, "checks/hand_check_travel_times.csv")
        ),
        paper1=paper1,
        origins=tuple(
            Origin(o["origin_id"], UnitId(o["unit_id"]), o["node_id"], float(o["population_share"]))
            for o in _features(pkg, "origins")
        ),
    )
