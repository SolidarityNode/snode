"""Data package validation, preview of changes and import (ADR 0013, accepted for v0.1).

A package (schema 2.x) is a directory or a ``.zip``/``.tar``/``.tar.gz`` archive with a
``manifest.json``, one GeoPackage ``layers.gpkg`` (one table per layer, in the projected CRS the
manifest declares) and CSV tables (UTF-8, comma delimiter, dot decimals, header row), all listed
with SHA-256 checksums, and a licence and attribution per layer. Import is two-step: a
**preview** of the changes against the active data version (features added, changed, closed per
layer, plus coverage changes), then the **import** after confirmation, in one transaction. The
imported version becomes active; older versions stay, and runs keep pointing to theirs.

Rules: re-importing the same version with the same content is a no-op; the same version with
different content, an incompatible schema version, a bad checksum, or a feature that disappears
(features are closed with ``valid_to``, never deleted) is refused with a clear message.
On import the baseline scenario gets a version for the new data and a baseline run is queued.
Edge-effect warnings (OQ-28, warning only): core units touching a buffer municipality whose
facility layer is ``missing``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import itertools
import json
import math
import re
import tarfile
import tempfile
import uuid
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from solidaritynode_core.accessibility import (
    directed_graph,
    reach_problems,
    slope_may_count_twice,
)
from solidaritynode_core.demand import UnitPopulation, groups_above_all
from solidaritynode_core.model import (
    OpeningHoursError,
    TransportMode,
    WeeklyHours,
    parse_opening_hours,
)
from solidaritynode_core.model.messages import message
from solidaritynode_core.model.opening_hours import WEEKDAYS
from solidaritynode_core.model.study_area import NetworkEdge
from solidaritynode_core.uncertainty.sampling import ParameterRow
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from solidaritynode_backend.config import Settings
from solidaritynode_backend.gpkg import GeoPackageError, read_geopackage
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import DataVersion, Scenario, ScenarioVersion
from solidaritynode_backend.schemas.scenario import SCENARIO_SCHEMA_VERSION, ScenarioBody
from solidaritynode_backend.services.parameter_set import (
    NUMBER_COLUMNS,
    SERVICE_COLUMNS,
    VALUE_COLUMNS,
    ZONE_TYPES,
    ParameterSetError,
    ParameterSetSummary,
    check_parameter_set,
    summary_dict,
)
from solidaritynode_backend.services.runs import (
    DEFAULT_MODEL_ID,
    CreatedRun,
    create_run,
    reference_problems,
)

__all__ = [
    "COVERAGE_LAYERS",
    "FEATURE_LAYERS",
    "SUPPORTED_SCHEMA_MAJOR",
    "ImportOutcome",
    "IncompatibleSchemaError",
    "PackageContent",
    "PackageError",
    "activate_version",
    "active_package_id",
    "import_package",
    "opened_package",
    "parse_csv",
    "preview_package",
    "read_package",
]

SUPPORTED_SCHEMA_MAJOR = 2
LAYERS_FILE = "layers.gpkg"
FORMAT = "solidaritynode-data-package"
FEATURE_LAYERS: dict[str, str] = {
    "municipalities": "municipality_id",
    "spatial_units": "unit_id",
    "facilities": "facility_id",
    "network_nodes": "node_id",
    "network_edges": "edge_id",
    "transit_stops": "stop_id",
    # Zone types for traffic and parking (schema 2.1, optional; #208, OQ-53, OQ-54).
    "zones": "zone_id",
    # Origins of each spatial unit with their population shares (schema 2.1, optional;
    # R13a, OQ-51; #194).
    "origins": "origin_id",
}
IGNORED_PROPERTIES: dict[str, tuple[str, ...]] = {"transit_stops": ("node_id", "walk_min")}
"""Properties of earlier packages that are accepted and not stored, per layer: the fixed link of
a stop to a walking node, which the model computes from the stop's position (OQ-59, #94, #292)."""
ORIGIN_SHARE_TOLERANCE = 1e-6
"""How far from 1 the shares of a unit's origins may add up (rounding)."""
REQUIRED_LAYERS = ("municipalities", "spatial_units", "network_nodes", "network_edges")
TABLE_FILES = {
    "groups": "tables/groups.csv",
    "services": "tables/services.csv",
    "population": "tables/population.csv",
    "total_population": "tables/total_population.csv",
    "parameter_values": "parameters/values.csv",
    "parameter_services": "parameters/services.csv",
    "facility_services": "tables/facility_services.csv",
    "hand_checks": "checks/hand_check_travel_times.csv",
    # Public transport timetable, a GTFS subset with the GTFS file names (schema 2.1, #64).
    "transit_routes": "transit/routes.txt",
    "transit_trips": "transit/trips.txt",
    "transit_stop_times": "transit/stop_times.txt",
    "transit_calendar": "transit/calendar.txt",
    # Optional: exceptions by date, copied from the feed; the model does not read them (#195).
    "transit_calendar_dates": "transit/calendar_dates.txt",
    "hand_check_transit": "checks/hand_check_transit.csv",
}
TRANSIT_TABLES = ("transit_routes", "transit_trips", "transit_stop_times", "transit_calendar")
GTFS_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
REQUIRED_TABLES = ("groups", "services", "population")
SPATIAL_UNIT_TYPES = ("postal_code", "local_community", "spatial_unit")
"""What the spatial units of a package are, for screens (schema 2.1, optional; default
``spatial_unit``): ``postal_code`` is a Greek postal code (ΤΚ, ταχυδρομικός κώδικας; #201);
``local_community`` (a Τοπική Κοινότητα) stays valid for packages made before #201."""
PARAMETER_TABLES = ("parameter_values", "parameter_services")
PARAMETER_FILES = tuple(TABLE_FILES[t] for t in PARAMETER_TABLES)
COVERAGE_LAYERS = ("boundaries", "population", "network", "facilities", "transit")
VERIFIED = "verified_by_municipality"
"""The one name of the verified state, for feature quality and layer coverage alike."""
QUALITY = frozenset({"open_data", "estimated", VERIFIED})
COVERAGE_STATUS = QUALITY | {"missing"}
# CSV tables: required columns and the numeric ones (dot decimals; "" allowed where optional).
TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "groups": ("group_id", "name", "definition_rule"),
    "services": ("service_id", "name", "service_unit", "max_acceptable_wait"),
    "population": ("unit_id", "group_id", "population"),
    "total_population": ("unit_id", "population"),
    # zone_type (#208) may be absent from packages made before it: read as empty.
    "parameter_values": tuple(c for c in VALUE_COLUMNS if c != "zone_type"),
    "parameter_services": SERVICE_COLUMNS,
    "facility_services": ("facility_id", "service_id", "places", "staff", "throughput"),
    "hand_checks": ("closed_edges", "mode", "unit_id", "facility_id", "travel_time_min"),
    "transit_routes": ("route_id", "route_type"),
    "transit_trips": ("route_id", "service_id", "trip_id"),
    "transit_stop_times": (
        "trip_id",
        "arrival_time",
        "departure_time",
        "stop_id",
        "stop_sequence",
    ),
    "transit_calendar": ("service_id", *GTFS_DAYS, "start_date", "end_date"),
    "transit_calendar_dates": ("service_id", "date", "exception_type"),
    "hand_check_transit": (
        "unit_id",
        "facility_id",
        "service_id",
        "day",
        "examined_time",
        "weight",
    ),
}
NUMERIC_COLUMNS: dict[str, tuple[tuple[str, bool], ...]] = {  # (column, optional)
    "population": (("population", False),),
    "total_population": (("population", False),),
    "parameter_values": tuple((c, True) for c in NUMBER_COLUMNS),
    "facility_services": (
        ("places", True),
        ("staff", True),
        ("throughput", True),
        ("staff_hours_week", True),
        ("declared_max_week", True),
    ),
    "hand_checks": (("travel_time_min", False),),
    "transit_routes": (("route_type", False),),
    "transit_stop_times": (("stop_sequence", False),),
    "hand_check_transit": (("weight", False),),
}
_GTFS_TIME = re.compile(r"^(\d{1,2}):([0-5]\d):([0-5]\d)$")
_GTFS_DATE = re.compile(r"^\d{8}$")
_NUMBER = re.compile(r"^-?\d+(\.\d+)?([eE][-+]?\d+)?$")
_COMMA_DECIMAL = re.compile(r"^-?\d+,\d+$")
META_KEYS = ("municipality_id", "role", "quality", "valid_from", "valid_to", "processing_note")
_SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_SCHEMA = re.compile(r"^(\d+)\.(\d+)$")
_CRS = re.compile(r"^EPSG:(\d{4,6})$")
_GEOM_HASH = "_geometry_sha256"


EDGE_TIME_COLUMNS = (
    "travel_time_walk_min",
    "travel_time_car_min",
    # To → from (ADR 0024, schema 2.1, optional): empty = not passable that way.
    "travel_time_walk_tf_min",
    "travel_time_car_tf_min",
)
HAND_CHECK_DIRECTIONS = ("", "to_facility", "from_facility")
"""Hand-check ``direction`` (schema 2.1, optional; empty or absent means ``to_facility``)."""


def _check_edge_times(eid: str, props: dict[str, Any]) -> None:
    """Refuse an edge time that is not a non-negative finite number (empty is allowed)."""
    for column in EDGE_TIME_COLUMNS:
        value = props.get(column)
        if value is None:
            continue
        if (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not math.isfinite(value)
            or value < 0
        ):
            raise PackageError(
                f"network_edges/{eid}: {column} must be a number of minutes >= 0 or empty, "
                f"got {value!r}"
            )


def _gtfs_seconds(where: str, value: str) -> int:
    """Seconds after midnight of a GTFS time (``H:MM:SS``; past 24:00 for trips after midnight)."""
    match = _GTFS_TIME.match(value.strip())
    if not match:
        raise PackageError(f"{where}: {value!r} is not a time HH:MM:SS")
    h, m, sec = (int(g) for g in match.groups())
    return h * 3600 + m * 60 + sec


def _check_transit(
    tables: dict[str, list[dict[str, Any]]],
    stops: dict[str, tuple[dict[str, Any], bytes]],
) -> None:
    """Check the public transport timetable and stops (schema 2.1, #64; OQ-52).

    The four GTFS tables come together, with the ``transit_stops`` layer; every reference
    resolves; a trip calls at its stops in ``stop_sequence`` order with times that never go
    back; the calendar has 0 or 1 per weekday and dates ``YYYYMMDD``. A stop needs only its
    position: the model places it on the nearest walking edge (OQ-59, #94).
    """
    present = [t for t in TRANSIT_TABLES if tables.get(t)]
    if not present:
        return
    if missing := [TABLE_FILES[t] for t in TRANSIT_TABLES if t not in present]:
        raise PackageError(f"public transport timetable incomplete: missing {', '.join(missing)}")
    if not stops:
        raise PackageError("public transport timetable without the transit_stops layer")
    calendar: set[str] = set()
    for n, row in enumerate(tables["transit_calendar"], start=2):
        where = f"{TABLE_FILES['transit_calendar']} line {n}"
        if any(row[d] not in ("0", "1") for d in GTFS_DAYS):
            raise PackageError(f"{where}: weekday columns must be 0 or 1")
        for d in ("start_date", "end_date"):
            if not _GTFS_DATE.match(row[d]):
                raise PackageError(f"{where}, {d}: {row[d]!r} is not a date YYYYMMDD")
        calendar.add(row["service_id"])
    for n, row in enumerate(tables.get("transit_calendar_dates", []), start=2):
        where = f"{TABLE_FILES['transit_calendar_dates']} line {n}"
        if row["service_id"] not in calendar:
            raise PackageError(f"{where}: service_id {row['service_id']!r} not in the calendar")
        if not _GTFS_DATE.match(row["date"]):
            raise PackageError(f"{where}, date: {row['date']!r} is not a date YYYYMMDD")
        if row["exception_type"] not in ("1", "2"):
            raise PackageError(f"{where}: exception_type must be 1 (added) or 2 (removed)")
    routes = {row["route_id"] for row in tables["transit_routes"]}
    trips: set[str] = set()
    for n, row in enumerate(tables["transit_trips"], start=2):
        where = f"{TABLE_FILES['transit_trips']} line {n}"
        if row["route_id"] not in routes:
            raise PackageError(f"{where}: unknown route_id {row['route_id']!r}")
        if row["service_id"] not in calendar:
            raise PackageError(f"{where}: service_id {row['service_id']!r} not in the calendar")
        if row["trip_id"] in trips:
            raise PackageError(f"{where}: trip {row['trip_id']} listed twice")
        trips.add(row["trip_id"])
    calls: dict[str, list[tuple[int, int, int, str]]] = {}
    for n, row in enumerate(tables["transit_stop_times"], start=2):
        where = f"{TABLE_FILES['transit_stop_times']} line {n}"
        if row["trip_id"] not in trips:
            raise PackageError(f"{where}: unknown trip_id {row['trip_id']!r}")
        if row["stop_id"] not in stops:
            raise PackageError(f"{where}: stop {row['stop_id']!r} not in transit_stops")
        arrival = _gtfs_seconds(f"{where}, arrival_time", row["arrival_time"])
        departure = _gtfs_seconds(f"{where}, departure_time", row["departure_time"])
        if departure < arrival:
            raise PackageError(f"{where}: departure before arrival")
        calls.setdefault(row["trip_id"], []).append(
            (int(float(row["stop_sequence"])), arrival, departure, where)
        )
    for trip, rows in calls.items():
        rows.sort()
        for (seq_a, _, dep_a, _), (seq_b, arr_b, _, where) in itertools.pairwise(rows):
            if seq_a == seq_b:
                raise PackageError(f"{where}: trip {trip} has stop_sequence {seq_b} twice")
            if arr_b < dep_a:
                raise PackageError(f"{where}: trip {trip} arrives before it left the stop before")
    if without := sorted(trips - set(calls)):
        raise PackageError(f"public transport: trips without stop times: {', '.join(without[:5])}")


def _check_elevation(nid: str, props: dict[str, Any]) -> None:
    """Refuse a node elevation that is not a finite number of metres (empty is allowed; #63)."""
    value = props.get("elevation_m")
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise PackageError(
            f"network_nodes/{nid}: elevation_m must be a number of metres or empty, got {value!r}"
        )


def _check_steps(eid: str, props: dict[str, Any]) -> None:
    """Refuse a ``steps`` flag that is not a boolean (0 or 1 in a GeoPackage; #63)."""
    value = props.get("steps")
    if value is None:
        return
    if value not in (0, 1):  # True and False compare equal to 1 and 0
        raise PackageError(
            f"network_edges/{eid}: steps must be true or false (1 or 0), got {value!r}"
        )
    props["steps"] = bool(value)


ZONED_LAYERS = ("spatial_units", "facilities", "network_edges")
"""Layers whose features carry a ``zone_type`` when the package has a zone layer (#208)."""


def _check_zones(features: dict[str, dict[str, tuple[dict[str, Any], bytes]]]) -> None:
    """Check the zone types of a package (schema 2.1, optional; #208, OQ-53, OQ-54).

    With a ``zones`` layer, every zone and every spatial unit, facility and network edge has a
    ``zone_type`` of urban, peri_urban or rural: the type of the zone it lies in (an edge that
    crosses a zone boundary is split there when the data are prepared, OQ-53). Without one, the
    features carry no zone type, and one value per parameter applies to the whole study area.
    """
    zoned = bool(features["zones"])
    for layer in ("zones", *ZONED_LAYERS):
        for fid, (props, _) in features[layer].items():
            value = props.get("zone_type")
            if value is None or value == "":
                if zoned:
                    raise PackageError(
                        f"{layer}/{fid}: zone_type is missing; with a zone layer every zone, "
                        "spatial unit, facility and network edge needs one"
                    )
                continue
            if value not in ZONE_TYPES:
                raise PackageError(
                    f"{layer}/{fid}: zone_type {value!r} is not one of {', '.join(ZONE_TYPES)}"
                )
            if not zoned:
                raise PackageError(
                    f"{layer}/{fid}: has a zone_type, but the package has no zones layer"
                )


def _check_origins(
    features: dict[str, dict[str, tuple[dict[str, Any], bytes]]], created: date
) -> None:
    """Check the origins of a package (schema 2.1, optional; R13a, OQ-51; #194).

    Without an ``origins`` layer each unit has one node. With one, every spatial unit has at
    least one origin, the shares of a unit sum to 1, and every origin is on a network node. An
    origin or a unit closed by the package's date (``valid_to``) stays in the package but does not
    count, as in the model: a package whose origins are all closed has one node per unit.
    """

    def is_open(props: dict[str, Any]) -> bool:
        valid_to = props.get("valid_to")
        return valid_to is None or date.fromisoformat(str(valid_to)) > created

    origins = features["origins"]
    if not origins:
        return
    units, nodes = features["spatial_units"], features["network_nodes"]
    shares: dict[str, float] = {}
    for oid, (props, _) in origins.items():
        unit = str(props.get("unit_id") or "")
        if unit not in units:
            raise PackageError(f"origins/{oid}: unit_id {unit!r} is not a spatial unit")
        node = str(props.get("node_id") or "")
        if node not in nodes:
            raise PackageError(f"origins/{oid}: node_id {node!r} not in the network")
        try:
            share = float(props.get("population_share"))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise PackageError(f"origins/{oid}: population_share must be a number") from None
        if not 0.0 < share <= 1.0:
            raise PackageError(f"origins/{oid}: population_share must be in (0, 1], got {share}")
        if is_open(props):
            shares[unit] = shares.get(unit, 0.0) + share
    if not shares:
        return
    open_units = {u for u, (props, _) in units.items() if is_open(props)}
    if missing := sorted(open_units - set(shares)):
        raise PackageError(
            "origins: every spatial unit needs at least one origin when the layer is given; "
            f"missing for {', '.join(missing)}"
        )
    off = [u for u in open_units & set(shares) if abs(shares[u] - 1.0) > ORIGIN_SHARE_TOLERANCE]
    if off:
        named = ", ".join(sorted(off))
        raise PackageError(f"origins: the population shares do not sum to 1 for {named}")


def _check_slope(
    eid: str, props: dict[str, Any], nodes: dict[str, tuple[dict[str, Any], bytes]]
) -> None:
    """Refuse a slope that is not a number, or flatter than its two ends allow (#91).

    ``slope_pct`` is the slope in % from ``from_node_id`` to ``to_node_id`` (schema 2.1). Where
    both ends have an elevation, it cannot be flatter than their difference over the length; it
    may be steeper (a slope measured along the edge, #105).
    """
    slope = props.get("slope_pct")
    if slope is None:
        return
    if isinstance(slope, bool) or not isinstance(slope, int | float) or not math.isfinite(slope):
        raise PackageError(f"network_edges/{eid}: slope_pct must be a number or empty")
    a = nodes[props["from_node_id"]][0].get("elevation_m")
    b = nodes[props["to_node_id"]][0].get("elevation_m")
    length = props.get("length_m")
    if a is None or b is None or not length:
        return
    ends = 100 * (b - a) / length
    if abs(slope) < abs(ends) - 0.01:
        raise PackageError(
            f"network_edges/{eid}: slope_pct {slope:g} is flatter than its ends allow "
            f"({ends:.3f} % from {props['from_node_id']} to {props['to_node_id']})"
        )


_EDGES_NAMED = 10
"""Edges named in one warning; the rest are counted."""


def _slope_warnings(edges: dict[str, tuple[dict[str, Any], Any]]) -> list[str]:
    """Warn about walking edges with a slope and different times per direction (#93; OQ-36).

    Walking times in a package are for flat ground and the platform adds the slope itself. Times
    that differ by direction may already contain it, and it would count twice. One warning, never
    a refusal.
    """
    found = sorted(
        eid
        for eid, (props, _) in edges.items()
        if props.get("valid_to") is None
        and slope_may_count_twice(
            props.get("slope_pct"),
            props.get("travel_time_walk_min"),
            props.get("travel_time_walk_tf_min"),
        )
    )
    if not found:
        return []
    named = ", ".join(found[:_EDGES_NAMED]) + (", …" if len(found) > _EDGES_NAMED else "")
    return [
        f"network_edges: {len(found)} walking edge(s) have a slope and different walking times per "
        f"direction ({named}). The platform adds the slope to walking times, so give them for flat "
        "ground, or the slope may count twice"
    ]


class PackageError(ValueError):
    """The package is invalid or cannot be imported."""


class IncompatibleSchemaError(PackageError):
    """The package's schema version is not supported by this installation."""


@dataclass
class PackageContent:
    """A validated package, ready to preview or import."""

    manifest: dict[str, Any]
    manifest_sha256: str
    srid: int
    features: dict[str, dict[str, tuple[dict[str, Any], bytes]]]
    records: dict[str, list[dict[str, Any]]]
    coverage: list[tuple[str, str, str, str]]
    warnings: list[str] = field(default_factory=list)
    parameter_set: ParameterSetSummary | None = None
    """Counts of the optional parameter set layer (schema 2.1, ADR 0021); ``None`` without it."""

    @property
    def package_id(self) -> str:
        """Return the package id."""
        return str(self.manifest["package_id"])

    @property
    def version(self) -> str:
        """Return the package version."""
        return str(self.manifest["version"])


# --- Reading and validating --------------------------------------------------------------------


def _safe_members(names: list[str]) -> None:
    for name in names:
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts:
            raise PackageError(f"unsafe path in archive: {name}")


def _package_root(directory: Path) -> Path:
    if (directory / "manifest.json").is_file():
        return directory
    candidates = [p for p in directory.iterdir() if (p / "manifest.json").is_file()]
    if len(candidates) == 1:
        return candidates[0]
    raise PackageError("manifest.json not found in the package")


@contextmanager
def opened_package(source: Path) -> Iterator[Path]:
    """Yield the package directory of ``source`` (a directory or an archive).

    Archives are extracted to a temporary directory, rejecting absolute paths, ``..`` and links.
    """
    if source.is_dir():
        yield _package_root(source)
        return
    if not source.is_file():
        raise PackageError(f"package not found: {source}")
    with tempfile.TemporaryDirectory(prefix="sn-package-") as tmp:
        target = Path(tmp)
        if zipfile.is_zipfile(source):
            with zipfile.ZipFile(source) as archive:
                _safe_members(archive.namelist())
                archive.extractall(target)
        elif tarfile.is_tarfile(source):
            with tarfile.open(source) as archive:
                _safe_members(archive.getnames())
                if any(not (m.isfile() or m.isdir()) for m in archive.getmembers()):
                    raise PackageError("archive contains links or special files")
                archive.extractall(target, filter="data")
        else:
            raise PackageError("not a directory, .zip or .tar archive")
        yield _package_root(target)


def _check_manifest(m: dict[str, Any]) -> int:
    if m.get("format") != FORMAT:
        raise PackageError(f"manifest format must be {FORMAT!r}")
    schema = str(m.get("schema_version", ""))
    match = _SCHEMA.match(schema)
    if not match:
        raise PackageError(f"invalid schema_version {schema!r} (expected MAJOR.MINOR)")
    if int(match.group(1)) != SUPPORTED_SCHEMA_MAJOR:
        raise IncompatibleSchemaError(
            f"package schema version {schema} is not supported: this installation reads "
            f"schema {SUPPORTED_SCHEMA_MAJOR}.x. Update SolidarityNode, or ask the hub for a "
            f"package in schema {SUPPORTED_SCHEMA_MAJOR}.x."
        )
    for key in ("package_id", "version", "created", "crs", "study_area", "coverage", "files"):
        if key not in m:
            raise PackageError(f"manifest: missing {key!r}")
    if not _SEMVER.match(str(m["version"])):
        raise PackageError(
            f"manifest: version {m['version']!r} is not semantic (MAJOR.MINOR.PATCH)"
        )
    try:
        date.fromisoformat(str(m["created"]))
    except ValueError:
        raise PackageError("manifest: created must be a date (YYYY-MM-DD)") from None
    crs = _CRS.match(str(m["crs"]))
    if not crs:
        raise PackageError("manifest: crs must look like EPSG:2100")
    area = m["study_area"]
    if m.get("spatial_unit_type", "spatial_unit") not in SPATIAL_UNIT_TYPES:
        raise PackageError(
            f"manifest: spatial_unit_type {m['spatial_unit_type']!r} is not one of "
            f"{', '.join(SPATIAL_UNIT_TYPES)}"
        )
    if not area.get("core_municipalities"):
        raise PackageError("manifest: study_area needs at least one core municipality")
    if not m.get("processing_notes"):
        raise PackageError("manifest: processing_notes (DP-NNN) are required")
    layers = m.get("layers")
    if not isinstance(layers, dict):
        raise PackageError("manifest: missing 'layers' (table, licence and attribution per layer)")
    for name, entry in layers.items():
        if name not in FEATURE_LAYERS:
            raise PackageError(f"manifest: unknown layer {name!r}")
        for key in ("table", "licence", "attribution"):
            if not str((entry or {}).get(key, "")).strip():
                raise PackageError(f"manifest: layer {name} needs a {key}")
    for name in REQUIRED_LAYERS:
        if name not in layers:
            raise PackageError(f"manifest: required layer {name} is missing")
    if not any(c.get("version") == m["version"] for c in m.get("changelog", [])):
        raise PackageError(f"manifest: changelog has no entry for version {m['version']}")
    for mun in [*area["core_municipalities"], *area.get("buffer_municipalities", [])]:
        layers = m["coverage"].get(mun)
        if layers is None:
            raise PackageError(f"manifest: no coverage for municipality {mun}")
        for layer in COVERAGE_LAYERS:
            entry = layers.get(layer)
            if not entry or entry.get("status") not in COVERAGE_STATUS:
                raise PackageError(f"manifest: coverage {mun}/{layer} needs a valid status")
    return int(crs.group(1))


def _check_files(directory: Path, m: dict[str, Any]) -> None:
    listed = set()
    for entry in m["files"]:
        rel = str(entry["path"])
        _safe_members([rel])
        listed.add(rel)
        path = directory / rel
        if not path.is_file():
            raise PackageError(f"file listed in manifest is missing: {rel}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry.get("sha256"):
            raise PackageError(f"checksum mismatch for {rel}: the file is damaged or was changed")
    on_disk = {
        p.relative_to(directory).as_posix()
        for p in directory.rglob("*")
        if p.is_file() and p.name != "manifest.json"
    }
    if extra := sorted(on_disk - listed):
        raise PackageError(f"files not listed in the manifest: {', '.join(extra)}")


def _csv(path: Path, rel: str, table: str) -> list[dict[str, Any]]:
    """Read a CSV table of a package directory (see :func:`parse_csv`)."""
    return parse_csv(path.read_bytes(), rel, table)


def parse_csv(raw: bytes, rel: str, table: str) -> list[dict[str, Any]]:
    """Read a CSV table in the package dialect, or refuse it with the reason.

    Dialect (ADR 0013): UTF-8 (a leading byte-order mark is tolerated), comma delimiter, dot as
    decimal separator, one header row with the expected column names. The hub reads uploaded
    parameter sets with it too (#121), so both sides refuse the same files.

    Args:
        raw: The file's bytes.
        rel: Its path in the package, for messages (for example ``parameters/values.csv``).
        table: The table name of :data:`TABLE_FILES` (sets the required and numeric columns).

    Returns:
        One dict per data row (column name to text); empty lines are skipped.

    Raises:
        PackageError: Naming the file, the line and the reason.
    """
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise PackageError(
            f"{rel}: not UTF-8 (a spreadsheet may have saved it as Windows-1253 or ISO-8859-7); "
            "save it as CSV UTF-8 with commas"
        ) from None
    lines = content.splitlines()
    header = lines[0] if lines else ""
    if not header.strip():
        raise PackageError(f"{rel}: empty file or no header row")
    if ";" in header and "," not in header:
        raise PackageError(
            f"{rel}: uses ';' as delimiter (as a Greek-locale spreadsheet does); the package "
            "format needs commas, with a dot as decimal separator"
        )
    if "\t" in header and "," not in header:
        raise PackageError(f"{rel}: uses tabs as delimiter; the package format needs commas")
    try:
        rows = list(csv.reader(io.StringIO(content, newline=""), strict=True))
    except csv.Error as exc:
        raise PackageError(f"{rel}: not valid CSV ({exc})") from None
    columns = rows[0]
    if missing := [c for c in TABLE_COLUMNS[table] if c not in columns]:
        raise PackageError(
            f"{rel}: header row lacks {', '.join(missing)} (found: {', '.join(columns)})"
        )
    out: list[dict[str, Any]] = []
    for n, values in enumerate(rows[1:], start=2):
        if not values:
            continue
        if len(values) != len(columns):
            hint = (
                " A comma used as decimal separator splits a number into two fields; use a dot."
                if len(values) > len(columns)
                else ""
            )
            raise PackageError(
                f"{rel} line {n}: {len(values)} fields, the header has {len(columns)}.{hint}"
            )
        row = dict(zip(columns, values, strict=True))
        for column, optional in NUMERIC_COLUMNS.get(table, ()):
            value = row.get(column, "").strip()  # optional columns may be absent (schema 2.0)
            if value == "" and optional:
                continue
            if _COMMA_DECIMAL.match(value):
                raise PackageError(
                    f"{rel} line {n}, {column}: {value!r} uses a comma as decimal separator; "
                    "use a dot (for example 4.5)"
                )
            if not _NUMBER.match(value):
                raise PackageError(f"{rel} line {n}, {column}: {value!r} is not a number")
        out.append(row)
    return out


def read_package(directory: Path) -> PackageContent:
    """Validate a package directory and return its content.

    Raises:
        IncompatibleSchemaError: On an unsupported schema version.
        PackageError: On any other problem (named in the message).
    """
    raw = (directory / "manifest.json").read_bytes()
    try:
        manifest: dict[str, Any] = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PackageError(f"manifest.json is not valid JSON: {exc}") from None
    srid = _check_manifest(manifest)
    _check_files(directory, manifest)
    listed = {str(e["path"]) for e in manifest["files"]}
    area = manifest["study_area"]
    municipalities = {*area["core_municipalities"], *area.get("buffer_municipalities", [])}

    if LAYERS_FILE not in listed:
        raise PackageError(f"required file missing: {LAYERS_FILE}")
    try:
        gpkg = read_geopackage(directory / LAYERS_FILE)
    except GeoPackageError as exc:
        raise PackageError(f"{LAYERS_FILE}: {exc}") from None
    declared = manifest["layers"]
    features: dict[str, dict[str, tuple[dict[str, Any], bytes]]] = {}
    for layer, key in FEATURE_LAYERS.items():
        if layer not in declared:
            features[layer] = {}
            continue
        table = str(declared[layer]["table"])
        source = gpkg.get(table)
        if source is None:
            raise PackageError(f"{LAYERS_FILE}: layer {layer} (table {table}) is missing")
        crs = (source.srs.organization.upper(), source.srs.organization_coordsys_id)
        if crs != ("EPSG", srid):
            raise PackageError(
                f"{LAYERS_FILE}/{table}: geometries are in {crs[0]}:{crs[1]}, but the manifest "
                f"declares EPSG:{srid}; reproject the layer or fix the manifest"
            )
        out: dict[str, tuple[dict[str, Any], bytes]] = {}
        for props, wkb in source.rows:
            fid = str(props.get(key) or "")
            if not fid:
                raise PackageError(f"{layer}: feature without {key}")
            if fid in out:
                raise PackageError(f"{layer}: duplicate id {fid}")
            if wkb is None:
                raise PackageError(f"{layer}/{fid}: missing geometry")
            for meta in META_KEYS:
                if meta not in props:
                    raise PackageError(f"{layer}/{fid}: missing {meta}")
            if props["role"] not in ("core", "buffer"):
                raise PackageError(f"{layer}/{fid}: role must be core or buffer")
            if props["quality"] not in QUALITY:
                raise PackageError(
                    f"{layer}/{fid}: unknown quality {props['quality']!r} "
                    f"(expected one of {', '.join(sorted(QUALITY))})"
                )
            if props["municipality_id"] not in municipalities:
                raise PackageError(f"{layer}/{fid}: municipality not in the study area")
            for d in ("valid_from", "valid_to"):
                if props[d] is not None:
                    try:
                        date.fromisoformat(str(props[d]))
                    except ValueError:
                        raise PackageError(f"{layer}/{fid}: {d} is not a date") from None
            for ignored in IGNORED_PROPERTIES.get(layer, ()):
                props.pop(ignored, None)
            props[_GEOM_HASH] = hashlib.sha256(wkb).hexdigest()
            out[fid] = (props, wkb)
        features[layer] = out

    tables: dict[str, list[dict[str, Any]]] = {}
    for table, rel in TABLE_FILES.items():
        if rel in listed:
            tables[table] = _csv(directory / rel, rel, table)
        elif table in REQUIRED_TABLES:
            raise PackageError(f"required table missing: {rel}")
        else:
            tables[table] = []

    nodes = features["network_nodes"]
    for nid, (props, _) in nodes.items():
        _check_elevation(nid, props)
    units = features["spatial_units"]
    for uid, (props, _) in units.items():
        if props.get("centroid_node_id") not in nodes:
            raise PackageError(f"spatial_units/{uid}: centroid node not in the network")
        props["population"] = {}
    for row in tables.pop("population"):
        if row["unit_id"] not in units:
            raise PackageError(f"population: unknown unit {row['unit_id']}")
        units[row["unit_id"]][0]["population"][row["group_id"]] = int(row["population"])
    for row in tables.pop("total_population"):  # optional (schema 2.1); all residents (OQ-6)
        if row["unit_id"] not in units:
            raise PackageError(f"total_population: unknown unit {row['unit_id']}")
        unit = units[row["unit_id"]][0]
        if "population_total" in unit:
            raise PackageError(f"total_population: unit {row['unit_id']} listed twice")
        unit["population_total"] = total = int(row["population"])
        if larger := sorted(g for g, n in unit["population"].items() if n > total):
            raise PackageError(  # Spec 01 R5: a group is never larger than all residents
                f"total_population: unit {row['unit_id']} has {total} residents, "
                f"fewer than group {', '.join(larger)}"
            )
    facilities = features["facilities"]
    for fid, (props, _) in facilities.items():
        if props.get("node_id") not in nodes:
            raise PackageError(f"facilities/{fid}: node {props.get('node_id')} not in the network")
        if props.get("unit_id") not in units:
            raise PackageError(f"facilities/{fid}: unit {props.get('unit_id')} unknown")
        if props.get("operating_hours_pattern"):
            try:  # the weekly pattern of the hub (schema 2.1, OQ-39); kept as JSON text
                WeeklyHours.from_json(str(props["operating_hours_pattern"]))
            except ValueError as exc:
                raise PackageError(f"facilities/{fid}: operating_hours_pattern: {exc}") from None
        props["services"] = {}
    for row in tables.pop("facility_services"):
        if row["facility_id"] not in facilities:
            raise PackageError(f"facility_services: unknown facility {row['facility_id']}")
        facilities[row["facility_id"]][0]["services"][row["service_id"]] = _capacity_fields(row)
    for eid, (props, _) in features["network_edges"].items():
        for end in ("from_node_id", "to_node_id"):
            if props.get(end) not in nodes:
                raise PackageError(f"network_edges/{eid}: {end} not in the network")
        _check_edge_times(eid, props)
        _check_steps(eid, props)
        _check_slope(eid, props, nodes)
    _check_transit(tables, features["transit_stops"])
    _check_zones(features)
    _check_origins(features, date.fromisoformat(str(manifest["created"])))
    for n, row in enumerate(tables.get("hand_checks", []), start=2):
        if row.get("direction", "") not in HAND_CHECK_DIRECTIONS:
            raise PackageError(
                f"{TABLE_FILES['hand_checks']} line {n}, direction: {row['direction']!r} is not "
                "to_facility or from_facility (empty means to_facility)"
            )

    parameter_set = _parameter_set(manifest, listed, tables, features, municipalities)
    reach_warnings = [*_reach_warnings(features), *_hours_warnings(features["facilities"])]
    reach_warnings += _service_hours_warnings(features["facilities"])
    reach_warnings += _slope_warnings(features["network_edges"])
    if parameter_set is not None:
        reach_warnings += _group_demand_warnings(tables, features)

    coverage = [
        (mun, layer, str(entry["status"]), str(entry.get("version", manifest["version"])))
        for mun, layers in sorted(manifest["coverage"].items())
        for layer, entry in sorted(layers.items())
    ]
    content = PackageContent(
        manifest=manifest,
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
        srid=srid,
        features=features,
        records=tables,
        coverage=coverage,
        parameter_set=parameter_set,
        warnings=reach_warnings,
    )
    return content


_REACH_TEXT = {
    "no_return": "reaches the main network but cannot come back from it",
    "no_exit": "can be reached from the main network but has no way out",
    "disconnected": "is not connected to the main network",
}


def _group_demand_warnings(
    tables: dict[str, list[dict[str, Any]]],
    features: dict[str, dict[str, tuple[dict[str, Any], bytes]]],
) -> list[str]:
    """Units where a group's demand exceeds all residents' at the most likely values (OQ-45).

    A warning, never a correction (Spec 01 R7); units without a total population are skipped.
    """
    rows = [ParameterRow.from_csv(r) for r in tables["parameter_values"]]
    units = [
        UnitPopulation(
            uid,
            props.get("municipality_id"),
            float(props["population_total"]),
            {g: float(n) for g, n in props.get("population", {}).items()},
        )
        for uid, (props, _) in features["spatial_units"].items()
        if "population_total" in props
    ]
    services = [str(s["service_id"]) for s in tables["services"]]
    return [
        f"spatial unit {f.unit}, group {f.group}, service {f.service}: at the most likely values "
        f"the group's demand ({f.group_demand:.3g}) exceeds that of all residents "
        f"({f.all_demand:.3g}); check the demand rates and intensities (OQ-45)"
        for f in groups_above_all(rows, units, services)
    ]


def _hours_warnings(facilities: dict[str, tuple[dict[str, Any], Any]]) -> list[str]:
    """Warn about each facility without weekly opening hours (OQ-39; a warning, not an error).

    Without them, "Find a service" knows only the hours of the services that have their own: for
    the others it lists the facility with "opening hours not given", not as closed.
    """
    return [
        f"facilities/{fid}: no opening hours (operating_hours_pattern); Find a service can "
        "tell when it is open only for services with their own hours"
        for fid, (props, _) in facilities.items()
        if not props.get("operating_hours_pattern")
    ]


def _service_hours_warnings(facilities: dict[str, tuple[dict[str, Any], Any]]) -> list[str]:
    """Warn about each service open while its facility is closed (#278; OQ-39, a warning only).

    "Find a service" and the capacity rule read the service's hours, and the facility's are shown
    on the study area page, so the two must agree. Facilities and services without hours are
    skipped.
    """
    return [
        f"facilities/{fid}, service {sid}: its opening hours ({service['opening_hours']}) are not "
        f"within the facility's ({props.get('operating_hours') or 'operating_hours_pattern'})"
        for fid, (props, _) in facilities.items()
        if props.get("operating_hours_pattern")
        for sid, service in props.get("services", {}).items()
        if service.get("opening_hours")
        and not WeeklyHours.from_json(str(props["operating_hours_pattern"])).covers(
            parse_opening_hours(service["opening_hours"])
        )
    ]


def _reach_warnings(features: dict[str, dict[str, Any]]) -> list[str]:
    """Warn about units and facilities off the main network of a mode (ADR 0024).

    Warnings only, as in the hub base step: real data near the edge of a study area has such
    cases. Closed features are left out.
    """

    def is_open(props: dict[str, Any]) -> bool:
        return props.get("valid_to") is None

    edges = []
    for eid, (props, _) in sorted(features["network_edges"].items()):
        if not is_open(props):
            continue
        there = {
            m: float(props[f"travel_time_{m.value}_min"])
            for m in (TransportMode.WALK, TransportMode.CAR)
            if props.get(f"travel_time_{m.value}_min") is not None
        }
        back: dict[TransportMode, float | None] = {
            m: None if props[c] is None else float(props[c])
            for m in (TransportMode.WALK, TransportMode.CAR)
            if (c := f"travel_time_{m.value}_tf_min") in props
        }
        edges.append(
            NetworkEdge(
                eid,
                str(props["from_node_id"]),
                str(props["to_node_id"]),
                there,
                reverse_travel_time_min=back or None,
                length_m=float(props["length_m"]) if props.get("length_m") else None,
            )
        )
    named: dict[str, str] = {}
    for uid, (props, _) in sorted(features["spatial_units"].items()):
        if is_open(props) and props.get("centroid_node_id"):
            named[f"spatial unit {uid}"] = str(props["centroid_node_id"])
    for fid, (props, _) in sorted(features["facilities"].items()):
        if is_open(props) and props.get("node_id"):
            named[f"facility {fid}"] = str(props["node_id"])
    warnings = []
    for mode in (TransportMode.WALK, TransportMode.CAR):
        problems = reach_problems(directed_graph(edges, mode), named)
        for name, problem in sorted(problems.items()):
            warnings.append(f"network, {mode.value}: {name} {_REACH_TEXT[problem]}")
    return warnings


SOURCE_LEVELS = ("declared", "facility_data", "regulatory", "expert")
"""Source ladder of facility capacity inputs, best first (OQ-42, Spec 01 R16)."""
_SOURCE_COLUMNS = {
    "places_source": "places",
    "staff_source": "staff",
    "hours_source": "opening_hours",
    "declared_source": "declared_max_week",
}


def _capacity_fields(row: dict[str, Any]) -> dict[str, Any]:
    """Return the capacity fields of one facility and service (OQ-42, Spec 01 §4.1).

    ``places``, ``staff`` and ``throughput`` as before (``throughput``: services actually
    delivered in a typical week, a check, R18); the optional ``staff_hours_week``,
    ``declared_max_week`` and ``opening_hours`` (template text, OQ-39) with
    ``opening_hours_week`` (hours open per week, from the weekly pattern); and ``sources``: the
    source-ladder level of each filled input (R16).
    """
    where = f"facility_services {row['facility_id']}/{row['service_id']}"

    def number(column: str) -> float | None:
        value = str(row.get(column, "")).strip()
        return float(value) if value else None

    fields: dict[str, Any] = {
        c: number(c)
        for c in ("places", "staff", "throughput", "staff_hours_week", "declared_max_week")
    }
    for column in ("staff_hours_week", "declared_max_week"):
        if (fields[column] or 0) < 0:
            raise PackageError(f"{where}: {column} must not be negative")
    opening = str(row.get("opening_hours", "")).strip()
    fields["opening_hours"] = opening or None
    fields["opening_hours_week"] = None
    if opening:
        try:
            pattern = parse_opening_hours(opening)
        except OpeningHoursError as exc:
            raise PackageError(
                f"{where}: opening_hours {opening!r} cannot be read at {exc.part!r} "
                "(expected for example 'Mo-Fr 08:00-16:00')"
            ) from None
        fields["opening_hours_week"] = sum(pattern.minutes_open(d) for d in WEEKDAYS) / 60
    sources: dict[str, str] = {}
    for column, field_name in _SOURCE_COLUMNS.items():
        level = str(row.get(column, "")).strip()
        if not level:
            continue
        if level not in SOURCE_LEVELS:
            raise PackageError(
                f"{where}: {column} {level!r} is not a source level "
                f"(expected one of {', '.join(SOURCE_LEVELS)})"
            )
        value = fields["opening_hours"] if field_name == "opening_hours" else fields[field_name]
        if field_name == "staff":
            value = fields["staff"] if fields["staff"] is not None else fields["staff_hours_week"]
        if value is None:
            raise PackageError(f"{where}: {column} is given, but {field_name} is empty")
        sources[field_name] = level
    fields["sources"] = sources
    return fields


def _parameter_set(
    manifest: dict[str, Any],
    listed: set[str],
    tables: dict[str, list[dict[str, Any]]],
    features: dict[str, dict[str, tuple[dict[str, Any], bytes]]],
    municipalities: set[str],
) -> ParameterSetSummary | None:
    """Check the optional ``parameters/`` layer (ADR 0021); both files or neither."""
    present = [TABLE_FILES[t] for t in PARAMETER_TABLES if TABLE_FILES[t] in listed]
    if not present:
        return None
    if len(present) == 1:
        raise PackageError(
            f"parameter set: {present[0]} without the other file of the parameters/ layer; "
            f"a package has both ({', '.join(PARAMETER_FILES)}) or neither"
        )
    minor = int(_SCHEMA.match(str(manifest["schema_version"])).group(2))  # type: ignore[union-attr]
    if minor < 1:
        raise PackageError("parameter set: the parameters/ layer needs schema 2.1 or later")
    try:
        return check_parameter_set(
            tables["parameter_values"],
            tables["parameter_services"],
            groups={str(g["group_id"]) for g in tables["groups"]},
            package_services={str(s["service_id"]) for s in tables["services"]},
            areas=municipalities | set(features["spatial_units"]),
            facilities=set(features["facilities"]),
            sources={str(s.get("name", "")) for s in manifest.get("sources", [])},
        )
    except ParameterSetError as exc:
        raise PackageError(str(exc)) from None


# --- Preview -----------------------------------------------------------------------------------


def _active(db: Session) -> DataVersion | None:
    return db.scalar(select(DataVersion).where(DataVersion.active))


def _semver(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def _diff_fields(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    keys = sorted(set(old) | set(new))
    out = []
    for k in keys:
        if old.get(k) != new.get(k):
            out.append("geometry" if k == _GEOM_HASH else k)
    return out


def active_package_id(db: Session) -> str | None:
    """Return the package (study area) id of the active data version, or ``None``."""
    active = _active(db)
    return None if active is None else active.package_id


def preview_package(db: Session, content: PackageContent) -> dict[str, Any]:
    """Compare a package with the active data version (nothing is written).

    Returns:
        ``status`` (``new``, ``update``, ``same_version``, ``conflict``, ``other_package``),
        per-layer ``added``/``changed``/``closed``/``removed`` feature ids, coverage changes,
        blocking ``problems`` and ``warnings``.
    """
    active = _active(db)
    existing = db.scalar(
        select(DataVersion).where(
            DataVersion.package_id == content.package_id, DataVersion.version == content.version
        )
    )
    problems: list[str] = []
    warnings = list(content.warnings)
    if existing is not None:
        status = (
            "same_version" if existing.manifest_sha256 == content.manifest_sha256 else "conflict"
        )
        if status == "conflict":
            problems.append(
                f"version {content.version} of {content.package_id} was already imported with "
                "different content; the hub must publish a new version number"
            )
    elif active is None:
        status = "new"
    elif active.package_id != content.package_id:
        status = "other_package"
        warnings.append(
            f"this package ({content.package_id}) is for a different study area than the active "
            f"data ({active.package_id})"
        )
    else:
        status = "update"
        if _semver(content.version) <= _semver(active.version):
            warnings.append(
                f"version {content.version} is not newer than the active {active.version}"
            )

    old: dict[str, dict[str, dict[str, Any]]] = {layer: {} for layer in FEATURE_LAYERS}
    old_coverage: dict[tuple[str, str], str] = {}
    if active is not None:
        for layer, fid, props in db.execute(
            text(
                "SELECT layer, feature_id, properties FROM data_features "
                "WHERE data_version_id = :dv"
            ),
            {"dv": active.id},
        ):
            ignored = IGNORED_PROPERTIES.get(layer, ())  # stored by an import before #292
            old.setdefault(layer, {})[fid] = {k: v for k, v in props.items() if k not in ignored}
        for mun, layer, cov in db.execute(
            text(
                "SELECT municipality_id, layer, status FROM data_coverage "
                "WHERE data_version_id = :dv"
            ),
            {"dv": active.id},
        ):
            old_coverage[(mun, layer)] = cov

    layers: dict[str, dict[str, Any]] = {}
    for layer in FEATURE_LAYERS:
        new = {fid: props for fid, (props, _) in content.features[layer].items()}
        before = old.get(layer, {})
        added = sorted(set(new) - set(before))
        removed = sorted(set(before) - set(new))
        closed, changed = [], []
        for fid in sorted(set(new) & set(before)):
            fields = _diff_fields(before[fid], new[fid])
            if before[fid].get("valid_to") is None and new[fid].get("valid_to") is not None:
                closed.append(fid)
                fields = [f for f in fields if f != "valid_to"]
            if fields:
                changed.append({"id": fid, "fields": fields})
        if removed and status == "update":
            problems.append(
                f"{layer}: features {', '.join(removed)} disappeared; packages must close "
                "features (valid_to), never delete them"
            )
        layers[layer] = {
            "added": added,
            "changed": changed,
            "closed": closed,
            "removed": removed,
            "unchanged": len(set(new) & set(before) - {c["id"] for c in changed} - set(closed)),
            "total": len(new),
        }
    coverage_changes = [
        {
            "municipality_id": mun,
            "layer": layer,
            "before": old_coverage.get((mun, layer)),
            "after": s,
        }
        for mun, layer, s, _ in content.coverage
        if old_coverage.get((mun, layer)) != s
    ]
    return {
        "package_id": content.package_id,
        "version": content.version,
        "schema_version": content.manifest["schema_version"],
        "created": content.manifest["created"],
        "synthetic": bool(content.manifest.get("synthetic", False)),
        "changelog": content.manifest.get("changelog", []),
        "active": {"package_id": active.package_id, "version": active.version} if active else None,
        "status": status,
        "layers": layers,
        "coverage_changes": coverage_changes if active is not None else [],
        "parameter_set": summary_dict(content.parameter_set),
        "problems": problems,
        "warnings": warnings,
    }


# --- Import ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ImportOutcome:
    """Result of :func:`import_package`."""

    data_version_id: int
    noop: bool
    preview: dict[str, Any]
    baseline_run_id: str | None
    revalidation: list[dict[str, Any]]


BASELINE_NAME = message("scenario.baseline_name")


def _baseline(
    db: Session, dv: DataVersion, user_id: int | None
) -> tuple[Scenario, ScenarioVersion]:
    scenario = db.scalar(select(Scenario).where(Scenario.is_baseline))
    if scenario is None:
        scenario = Scenario(
            id=uuid.uuid4(), owner_id=None, visibility="shared", is_baseline=True, latest_version=0
        )
        db.add(scenario)
        db.flush()
    scenario.latest_version += 1
    scenario.updated_at = datetime.now(UTC)
    version = ScenarioVersion(
        scenario_id=scenario.id,
        version=scenario.latest_version,
        name=BASELINE_NAME,
        description=msg("scenario.baseline_description", package=dv.package_id, version=dv.version),
        schema_version=SCENARIO_SCHEMA_VERSION,
        body=ScenarioBody().model_dump(),
        data_version_id=dv.id,
        created_by=user_id,
    )
    db.add(version)
    db.flush()
    return scenario, version


def revalidate_scenarios(db: Session, data_version_id: int) -> list[dict[str, Any]]:
    """Check the latest version of every scenario against a data version.

    Returns:
        One entry per scenario whose references do not resolve, with the problems.
    """
    report = []
    for scenario, version in db.execute(
        select(Scenario, ScenarioVersion)
        .join(
            ScenarioVersion,
            (ScenarioVersion.scenario_id == Scenario.id)
            & (ScenarioVersion.version == Scenario.latest_version),
        )
        .where(Scenario.deleted_at.is_(None), Scenario.is_baseline.is_(False))
    ):
        problems = reference_problems(
            db, ScenarioBody.model_validate(version.body), data_version_id
        )
        if problems:
            report.append(
                {"scenario_id": str(scenario.id), "name": version.name, "problems": problems}
            )
    return report


def import_package(
    db: Session, settings: Settings, content: PackageContent, user_id: int | None
) -> ImportOutcome:
    """Import a validated package in one transaction and make it the active data version.

    Raises:
        PackageError: If the preview has blocking problems.
    """
    preview = preview_package(db, content)
    if preview["problems"]:
        raise PackageError("; ".join(preview["problems"]))
    if preview["status"] == "same_version":
        existing = db.scalar(
            select(DataVersion).where(
                DataVersion.package_id == content.package_id,
                DataVersion.version == content.version,
            )
        )
        assert existing is not None
        return ImportOutcome(existing.id, True, preview, None, [])

    dv = DataVersion(
        package_id=content.package_id,
        version=content.version,
        schema_version=str(content.manifest["schema_version"]),
        created=date.fromisoformat(str(content.manifest["created"])),
        srid=content.srid,
        manifest=content.manifest,
        manifest_sha256=content.manifest_sha256,
        active=False,
        imported_by=user_id,
    )
    db.add(dv)
    db.flush()
    rows = [
        {
            "dv": dv.id,
            "layer": layer,
            "fid": fid,
            "props": json.dumps(props),
            "geom": geometry,
            "srid": content.srid,
        }
        for layer, items in content.features.items()
        for fid, (props, geometry) in items.items()
    ]
    db.execute(
        text(
            "INSERT INTO data_features (data_version_id, layer, feature_id, properties, geom) "
            "VALUES (:dv, :layer, :fid, CAST(:props AS jsonb), "
            "ST_GeomFromWKB(:geom, :srid))"
        ),
        rows,
    )
    records = [
        {"dv": dv.id, "t": table, "n": n, "props": json.dumps(row)}
        for table, table_rows in content.records.items()
        for n, row in enumerate(table_rows)
    ]
    if records:
        db.execute(
            text(
                "INSERT INTO data_records (data_version_id, table_name, row_no, properties) "
                "VALUES (:dv, :t, :n, CAST(:props AS jsonb))"
            ),
            records,
        )
    db.execute(
        text(
            "INSERT INTO data_coverage (data_version_id, municipality_id, layer, status, "
            "layer_version) VALUES (:dv, :m, :l, :s, :v)"
        ),
        [{"dv": dv.id, "m": m, "l": layer, "s": s, "v": v} for m, layer, s, v in content.coverage],
    )
    # Edge-effect warnings (OQ-28): `detail` is the neighbouring municipality without facility
    # data; the interface writes the sentence in the user's language (#250).
    db.execute(
        text(
            """
            INSERT INTO data_warnings (data_version_id, unit_id, code, detail)
            SELECT DISTINCT u.data_version_id, u.feature_id, 'edge_effect', m.feature_id
            FROM data_features u
            JOIN data_features m
              ON m.data_version_id = u.data_version_id AND m.layer = 'municipalities'
            JOIN data_coverage c
              ON c.data_version_id = u.data_version_id AND c.municipality_id = m.feature_id
             AND c.layer = 'facilities' AND c.status = 'missing'
            WHERE u.data_version_id = :dv AND u.layer = 'spatial_units'
              AND u.properties->>'role' = 'core' AND m.properties->>'role' = 'buffer'
              AND ST_Intersects(u.geom, m.geom)
            """
        ),
        {"dv": dv.id},
    )
    db.execute(update(DataVersion).where(DataVersion.active).values(active=False))
    db.flush()
    dv.active = True
    db.flush()
    scenario, version = _baseline(db, dv, user_id)
    baseline = _queue_baselines(db, settings, scenario, version, dv, user_id)
    revalidation = revalidate_scenarios(db, dv.id)
    return ImportOutcome(dv.id, False, preview, str(baseline.run.id), revalidation)


def _queue_baselines(
    db: Session,
    settings: Settings,
    scenario: Scenario,
    version: ScenarioVersion,
    dv: DataVersion,
    user_id: int | None,
) -> CreatedRun:
    """Queue the baseline runs of a data version and return the main one (#72).

    The main run uses the model :func:`choose_model` gives (Paper 1 with a parameter set). When
    that is not the diagnostic model, a second baseline run with ``diagnostic-v0`` is queued:
    the companion runs of scenarios (their travel times, #78) are compared with it.
    """
    main = create_run(db, settings, scenario, version, dv, created_by=user_id)
    if main.run.model_id != DEFAULT_MODEL_ID:
        create_run(
            db, settings, scenario, version, dv, created_by=user_id, model_id=DEFAULT_MODEL_ID
        )
    return main


def activate_version(
    db: Session, settings: Settings, data_version_id: int, user_id: int | None
) -> ImportOutcome:
    """Make an earlier imported data version active again (rollback, ADR 0013).

    Like an import: the baseline scenario gets a version for this data, a baseline run is queued
    (or its finished one with the same inputs reused, ADR 0017) and every scenario is revalidated
    against it. Nothing is deleted; runs keep pointing to the data version they used.

    Raises:
        KeyError: If the data version does not exist.
        PackageError: If it is already active.
    """
    dv = db.get(DataVersion, data_version_id)
    if dv is None:
        raise KeyError(data_version_id)
    if dv.active:
        raise PackageError(f"data version {dv.package_id} {dv.version} is already active")
    db.execute(update(DataVersion).where(DataVersion.active).values(active=False))
    db.flush()
    dv.active = True
    db.flush()
    scenario, version = _baseline(db, dv, user_id)
    baseline = _queue_baselines(db, settings, scenario, version, dv, user_id)
    revalidation = revalidate_scenarios(db, dv.id)
    return ImportOutcome(dv.id, False, {}, str(baseline.run.id), revalidation)


def stage_upload(settings: Settings, data: bytes) -> str:
    """Store an uploaded archive for a later import; return its staging id."""
    staging_id = uuid.uuid4().hex
    target = settings.results_dir / "staging" / f"{staging_id}.pkg"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return staging_id


def staged_path(settings: Settings, staging_id: str) -> Path:
    """Return the path of a staged upload.

    Raises:
        PackageError: If the id is malformed or unknown.
    """
    if not re.fullmatch(r"[0-9a-f]{32}", staging_id):
        raise PackageError("invalid staging id")
    path = settings.results_dir / "staging" / f"{staging_id}.pkg"
    if not path.is_file():
        raise PackageError("staged package not found; upload it again")
    return path


def available_packages(settings: Settings) -> list[dict[str, Any]]:
    """List package directories under ``packages_dir`` (offered on the Admin screen)."""
    out: list[dict[str, Any]] = []
    root = settings.packages_dir
    if not root.is_dir():
        return out
    for path in sorted(root.iterdir()):
        manifest = path / "manifest.json"
        if path.is_dir() and manifest.is_file():
            try:
                m = json.loads(manifest.read_text("utf-8"))
            except json.JSONDecodeError:
                continue
            out.append(
                {
                    "name": path.name,
                    "package_id": m.get("package_id"),
                    "version": m.get("version"),
                    "created": m.get("created"),
                }
            )
    return out


def available_path(settings: Settings, name: str) -> Path:
    """Return the directory of an available package by name.

    Raises:
        PackageError: If the name is not an available package.
    """
    if name not in {p["name"] for p in available_packages(settings)}:
        raise PackageError(f"package {name!r} is not available on this server")
    return settings.packages_dir / name


def archive_directory(directory: Path) -> bytes:
    """Return a zip archive of a package directory (used by tests and the CLI)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(directory).as_posix())
    return buffer.getvalue()
