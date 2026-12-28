"""Build a core :class:`~solidaritynode_core.model.StudyArea` from one stored data version.

Only features open in that version are handed to models: a feature is open when ``valid_to`` is
empty or after the package date (features are closed, never deleted; ADR 0013).
"""

from __future__ import annotations

from datetime import date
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
    WeeklyHours,
    parse_opening_hours,
)
from sqlalchemy import text
from sqlalchemy.orm import Session

from solidaritynode_backend.orm import DataVersion
from solidaritynode_backend.services.parameter_overrides import Effective, effective_set

__all__ = ["is_open", "load_study_area", "parameter_set_version"]

_MODE_COLUMNS = {
    TransportMode.WALK: "travel_time_walk_min",
    TransportMode.CAR: "travel_time_car_min",
}
# To → from (ADR 0024, schema 2.1, optional): a missing column means the same time both ways,
# an empty value that the edge cannot be travelled that way.
_REVERSE_COLUMNS = {
    TransportMode.WALK: "travel_time_walk_tf_min",
    TransportMode.CAR: "travel_time_car_tf_min",
}


def _reverse(edge: dict[str, Any]) -> dict[TransportMode, float | None] | None:
    """Return the to → from times of an edge's properties, or ``None`` without the columns."""
    present = {m: c for m, c in _REVERSE_COLUMNS.items() if c in edge}
    if not present:
        return None
    return {m: None if edge[c] is None else float(edge[c]) for m, c in present.items()}


def is_open(properties: dict[str, Any], on: date) -> bool:
    """Return whether a feature is open (not closed) on ``on``."""
    valid_to = properties.get("valid_to")
    return valid_to is None or date.fromisoformat(valid_to) > on


def _num(value: object) -> float | None:
    return None if value is None or value == "" else float(str(value))


# Columns of tables/facility_services.csv rebuilt from the stored capacity fields (OQ-42).
_SOURCE_COLUMNS = {
    "places": "places_source",
    "staff": "staff_source",
    "opening_hours": "hours_source",
    "declared_max_week": "declared_source",
}


def _text(value: object) -> str:
    """A stored value as the text of a package cell (empty for none)."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def parameter_set_version(dv: DataVersion, override_set: int = 0) -> str:
    """Version of the effective parameter set (ADR 0021): ``<package> <version>+local.<N>``."""
    return f"{dv.package_id} {dv.version}+local.{override_set}"


def _paper1(
    dv: DataVersion,
    units: list[dict[str, Any]],
    facilities: list[dict[str, Any]],
    records: dict[str, list[dict[str, Any]]],
    effective: Effective | None,
) -> Paper1Inputs | None:
    """Inputs of the Paper 1 model, when the package has a parameter set (Spec 01 §8.3)."""
    if effective is None:
        return None
    rows = []
    for f in facilities:
        for sid, c in sorted(f.get("services", {}).items()):
            row = {"facility_id": f["facility_id"], "service_id": sid}
            for column in (
                "places",
                "staff",
                "throughput",
                "staff_hours_week",
                "opening_hours",
                "declared_max_week",
            ):
                row[column] = _text(c.get(column))
            for field, column in _SOURCE_COLUMNS.items():
                row[column] = str(c.get("sources", {}).get(field, ""))
            rows.append(row)
    return Paper1Inputs(
        parameter_set_version=effective.version,
        parameter_rows=tuple(effective.values),
        service_rows=tuple(effective.services),
        facility_service_rows=tuple(rows),
        total_population={
            UnitId(u["unit_id"]): float(u["population_total"])
            for u in units
            if u.get("population_total") is not None
        },
        unit_municipality={UnitId(u["unit_id"]): str(u.get("municipality_id", "")) for u in units},
        # Zone types for traffic and parking (schema 2.1, optional; OQ-53, OQ-54; #204).
        unit_zone={UnitId(u["unit_id"]): str(u["zone_type"]) for u in units if u.get("zone_type")},
        facility_zone={
            FacilityId(f["facility_id"]): str(f["zone_type"])
            for f in facilities
            if f.get("zone_type")
        },
        # The hub's buffer limit, for the edge-effect test (OQ-28 decision 3; #198).
        buffer_limit_min=_buffer_limit(dv),
    )


def _buffer_limit(dv: DataVersion) -> float | None:
    """``buffer.time_limit_min`` of a ``travel_time`` buffer in the manifest, if any."""
    buffer = (dv.manifest or {}).get("buffer") or {}
    limit = buffer.get("time_limit_min")
    return float(limit) if buffer.get("rule") == "travel_time" and limit else None


def load_study_area(db: Session, data_version_id: int, override_set: int = 0) -> StudyArea:
    """Read the study area of ``data_version_id`` (open features only).

    With a parameter set in the package, the Paper 1 inputs are filled too (Spec 01 §8.3;
    ADR 0021): the effective parameter rows with local override set ``override_set`` (``0``:
    the package rows only), the service configuration, the capacity fields of the open
    facilities, all residents per unit and each unit's municipality.
    """
    dv = db.get(DataVersion, data_version_id)
    if dv is None:
        raise KeyError(f"data version {data_version_id} not found")
    layers: dict[str, list[dict[str, Any]]] = {}
    for layer, props in db.execute(
        text(
            "SELECT layer, properties FROM data_features WHERE data_version_id = :dv "
            "ORDER BY layer, feature_id"
        ),
        {"dv": data_version_id},
    ):
        layers.setdefault(layer, []).append(props)
    records: dict[str, list[dict[str, Any]]] = {}
    for table, props in db.execute(
        text(
            "SELECT table_name, properties FROM data_records WHERE data_version_id = :dv "
            "ORDER BY table_name, row_no"
        ),
        {"dv": data_version_id},
    ):
        records.setdefault(table, []).append(props)

    positions = {
        str(node): (float(x), float(y))
        for node, x, y in db.execute(
            text(
                "SELECT feature_id, ST_X(geom), ST_Y(geom) FROM data_features "
                "WHERE data_version_id = :dv AND layer = 'network_nodes'"
            ),
            {"dv": data_version_id},
        )
    }

    units = [u for u in layers.get("spatial_units", []) if is_open(u, dv.created)]
    facilities = [f for f in layers.get("facilities", []) if is_open(f, dv.created)]
    nodes = [n for n in layers.get("network_nodes", []) if is_open(n, dv.created)]
    edges = [e for e in layers.get("network_edges", []) if is_open(e, dv.created)]

    def capacity(f: dict[str, Any]) -> dict[ServiceId, CapacityInputs]:
        return {
            ServiceId(sid): CapacityInputs(
                _num(c["places"]),
                _num(c["staff"]),
                _num(c["throughput"]),
                # The OQ-42 inputs a scenario may change (#78); absent before schema 2.1.
                staff_hours=_num(c.get("staff_hours_week")),
                opening_hours=_num(c.get("opening_hours_week")),
            )
            for sid, c in sorted(f.get("services", {}).items())
        }

    return StudyArea(
        package_id=dv.package_id,
        package_version=dv.version,
        units=tuple(
            SpatialUnit(
                UnitId(u["unit_id"]),
                population_by_group={
                    GroupId(g): float(n) for g, n in sorted(u.get("population", {}).items())
                },
            )
            for u in units
        ),
        unit_roles={UnitId(u["unit_id"]): u["role"] for u in units},
        unit_nodes={UnitId(u["unit_id"]): u["centroid_node_id"] for u in units},
        groups=tuple(
            PopulationGroup(GroupId(g["group_id"]), g["name"], g["definition_rule"])
            for g in records.get("groups", [])
        ),
        services=tuple(
            Service(ServiceId(s["service_id"]), s["name"], ServiceUnit(s["service_unit"]))
            for s in records.get("services", [])
        ),
        facilities=tuple(
            Facility(
                FacilityId(f["facility_id"]),
                f["name"],
                f["facility_type"],
                frozenset(capacity(f)),
                capacity=capacity(f),
                operating_hours=f.get("operating_hours") or None,
                weekly_hours=(
                    WeeklyHours.from_json(f["operating_hours_pattern"])
                    if f.get("operating_hours_pattern")
                    else None
                ),
                # The text was checked at import, so it parses.
                service_hours={
                    ServiceId(sid): parse_opening_hours(c["opening_hours"])
                    for sid, c in sorted(f.get("services", {}).items())
                    if c.get("opening_hours")
                },
            )
            for f in facilities
        ),
        facility_nodes={FacilityId(f["facility_id"]): f["node_id"] for f in facilities},
        facility_units={FacilityId(f["facility_id"]): UnitId(f["unit_id"]) for f in facilities},
        node_units={n["node_id"]: UnitId(n["unit_id"]) for n in nodes},
        edges=tuple(
            NetworkEdge(
                e["edge_id"],
                e["from_node_id"],
                e["to_node_id"],
                {m: float(e[c]) for m, c in _MODE_COLUMNS.items() if e.get(c) is not None},
                bool(e.get("closable", False)),
                _reverse(e),
                _num(e.get("length_m")) or None,
                e.get("zone_type") or None,
                _num(e.get("slope_pct")),
            )
            for e in edges
        ),
        # For the slope of a new walking edge of a scenario (OQ-36).
        node_elevations={
            n["node_id"]: float(n["elevation_m"]) for n in nodes if n.get("elevation_m") is not None
        },
        node_positions={n["node_id"]: positions[n["node_id"]] for n in nodes},
        hand_checks=tuple(
            HandCheck(
                frozenset(filter(None, str(r["closed_edges"]).split(";"))),
                TransportMode(r["mode"]),
                UnitId(r["unit_id"]),
                FacilityId(r["facility_id"]),
                float(r["travel_time_min"]),
                r.get("direction") or "to_facility",
            )
            for r in records.get("hand_checks", [])
        ),
        # Origins of each unit (R13a, OQ-51; #194); none without the layer.
        origins=tuple(
            Origin(
                str(o["origin_id"]),
                UnitId(str(o["unit_id"])),
                str(o["node_id"]),
                float(o["population_share"]),
                str(o["zone_type"]) if o.get("zone_type") else None,
            )
            for o in layers.get("origins", [])
            if is_open(o, dv.created) and str(o["unit_id"]) in {str(u["unit_id"]) for u in units}
        ),
        paper1=_paper1(
            dv,
            units,
            facilities,
            records,
            effective_set(db, dv, override_set) if "parameter_values" in records else None,
        ),
    )
