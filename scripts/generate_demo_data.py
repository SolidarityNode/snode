#!/usr/bin/env python3
"""Generate the synthetic demo dataset in ``data/synthetic/demo/``.

Everything here is invented: two fictional municipalities placed in open sea (EPSG:2100
coordinates in the Ionian Sea, so they cannot be mistaken for a real place), placeholder
populations, services, facilities and capacities. **No value is a research parameter**; they
only exercise mechanics (loading, joins, shortest paths, scenario overlays).

Standard library only, deterministic (no randomness), so the output is reproducible:

    python3 scripts/generate_demo_data.py

Writes GeoPackage layers (``demo.gpkg``), CSV tables, one scenario as JSON, a ``manifest.json``
with SHA-256 checksums, and the hand-check table of shortest travel times. Processing note:
``docs/data-processing/DP-001-synthetic-demo-dataset.md``.
"""

from __future__ import annotations

import csv
import hashlib
import heapq
import json
import struct
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "synthetic" / "demo"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend" / "src"))

from solidaritynode_backend.gpkg import Srs, write_geopackage  # noqa: E402  (standard library only)
GENERATED = "2026-11-24"
PACKAGE_VERSION = "0.1.0"

SRID = 2100
SRS_WKT = (
    'PROJCS["GGRS87 / Greek Grid",GEOGCS["GGRS87",DATUM["Greek_Geodetic_Reference_System_1987",'
    'SPHEROID["GRS 1980",6378137,298.257222101,AUTHORITY["EPSG","7019"]],'
    'TOWGS84[-199.87,74.79,246.62,0,0,0,0],AUTHORITY["EPSG","6121"]],'
    'PRIMEM["Greenwich",0,AUTHORITY["EPSG","8901"]],'
    'UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],AUTHORITY["EPSG","4121"]],'
    'PROJECTION["Transverse_Mercator"],PARAMETER["latitude_of_origin",0],'
    'PARAMETER["central_meridian",24],PARAMETER["scale_factor",0.9996],'
    'PARAMETER["false_easting",500000],PARAMETER["false_northing",0],'
    'UNIT["metre",1,AUTHORITY["EPSG","9001"]],AXIS["Easting",EAST],AXIS["Northing",NORTH],'
    'AUTHORITY["EPSG","2100"]]'
)
# Origin of the fictional grid, in metres (EPSG:2100). Open sea, about 35° N 20° E.
X0, Y0 = 130_000.0, 3_880_000.0
KM = 1000.0

# Placeholder speeds chosen so that times are round numbers: minutes per kilometre.
MIN_PER_KM = {"walk": 12.0, "car": 2.0}

VALID_FROM = "2026-01-01"

MUNICIPALITIES = [
    # id, name, role, (x0, y0, x1, y1) in km
    ("M-A", "Municipality A (fictional)", "core", (0, 0, 6, 4)),
    ("M-B", "Municipality B (fictional)", "buffer", (6, 0, 8, 4)),
]

UNITS = [
    # unit_id, municipality_id, role, (x0, y0, x1, y1) in km; centroid = square centre
    ("A1", "M-A", "core", (0, 0, 2, 2)),
    ("A2", "M-A", "core", (2, 0, 4, 2)),
    ("A3", "M-A", "core", (4, 0, 6, 2)),
    ("A4", "M-A", "core", (0, 2, 2, 4)),
    ("A5", "M-A", "core", (2, 2, 4, 4)),
    ("A6", "M-A", "core", (4, 2, 6, 4)),
    ("B1", "M-B", "buffer", (6, 0, 8, 2)),
    ("B2", "M-B", "buffer", (6, 2, 8, 4)),
]

GROUPS = [
    ("G-OLD", "Older people (synthetic)", "age >= 65 (placeholder rule)"),
    ("G-MOB", "Mobility-limited (synthetic)", "reported mobility limitation (placeholder rule)"),
    ("G-LOW", "Low income (synthetic)", "household income below a threshold (placeholder rule)"),
]

# Placeholder head counts. Groups may overlap (OQ-6): do not sum across groups.
POPULATION = {
    "A1": (310, 95, 220),
    "A2": (540, 160, 410),
    "A3": (275, 80, 190),
    "A4": (190, 70, 85),
    "A5": (420, 120, 300),
    "A6": (350, 105, 260),
    "B1": (230, 60, 150),
    "B2": (160, 45, 120),
}

# Placeholder head counts of **all residents** per unit (OQ-6: everyone competes for capacity).
# Each total is at least every group of its unit (Spec 01 R5).
TOTAL_POPULATION = {
    "A1": 1450,
    "A2": 2380,
    "A3": 1210,
    "A4": 860,
    "A5": 1920,
    "A6": 1600,
    "B1": 1040,
    "B2": 720,
}

SERVICES = [
    # id, name, service unit (core ServiceUnit), placeholder max acceptable wait (ISO 8601)
    ("S-HC", "Home care (synthetic)", "hour", "P7D"),
    ("S-SD", "Social services desk (synthetic)", "appointment", "P14D"),
]

# Paper 1 parameter set (ADR 0021 schema, Spec 01 §4.2): **placeholders only**, invented to
# exercise the mechanics; never read them as research values (R15, OQ-45). Columns of
# parameters/values.csv; empty strings are "not specific" keys or unused distribution columns.
PARAMETER_COLUMNS = (
    "parameter",
    "group_id",
    "service_id",
    "mode",
    "component",
    "area_id",
    "facility_id",
    "family",
    "low",
    "most_likely",
    "high",
    "alpha",
    "beta",
    "median",
    "gsd",
    "value",
    "unit",
    "source",
    "source_level",
    "note",
)
PARAMETER_SOURCE = "SolidarityNode synthetic demo dataset"


def _row(
    parameter: str, family: str, numbers: dict[str, float], unit: str, **keys: str
) -> tuple[str, ...]:
    level = keys.pop("level", "")
    note = keys.pop("note", "placeholder")
    out = {c: "" for c in PARAMETER_COLUMNS}
    out.update(parameter=parameter, family=family, unit=unit, source=PARAMETER_SOURCE)
    out.update(source_level=level, note=note, **keys)
    out.update({k: f"{v:g}" for k, v in numbers.items()})
    return tuple(out[c] for c in PARAMETER_COLUMNS)


def _pert(low: float, most_likely: float, high: float) -> dict[str, float]:
    return {"low": low, "most_likely": most_likely, "high": high}


_RATE = "share per week"
_INTENSITY = "service units per person per week"
PARAMETER_VALUES = [
    # Demand rate per week: all residents and each group, per service (OQ-6, OQ-25).
    _row(
        "demand_rate", "beta", {"alpha": 6, "beta": 994}, _RATE, group_id="ALL", service_id="S-HC"
    ),
    _row(
        "demand_rate", "pert", _pert(0.005, 0.012, 0.02), _RATE, group_id="G-OLD", service_id="S-HC"
    ),
    _row(
        "demand_rate", "pert", _pert(0.01, 0.02, 0.035), _RATE, group_id="G-MOB", service_id="S-HC"
    ),
    _row(
        "demand_rate",
        "pert",
        _pert(0.002, 0.004, 0.007),
        _RATE,
        group_id="G-LOW",
        service_id="S-HC",
    ),
    _row(
        "demand_rate", "beta", {"alpha": 3, "beta": 197}, _RATE, group_id="ALL", service_id="S-SD"
    ),
    _row(
        "demand_rate", "pert", _pert(0.01, 0.02, 0.035), _RATE, group_id="G-OLD", service_id="S-SD"
    ),
    _row(
        "demand_rate", "pert", _pert(0.01, 0.0175, 0.03), _RATE, group_id="G-MOB", service_id="S-SD"
    ),
    _row(
        "demand_rate", "pert", _pert(0.015, 0.025, 0.04), _RATE, group_id="G-LOW", service_id="S-SD"
    ),
    # Intensity k: hours of home care, one appointment at the desk.
    _row("intensity", "pert", _pert(2, 3, 5), _INTENSITY, group_id="ALL", service_id="S-HC"),
    _row("intensity", "pert", _pert(3, 4, 6), _INTENSITY, group_id="G-OLD", service_id="S-HC"),
    _row("intensity", "pert", _pert(3, 5, 8), _INTENSITY, group_id="G-MOB", service_id="S-HC"),
    _row("intensity", "pert", _pert(2, 3, 5), _INTENSITY, group_id="G-LOW", service_id="S-HC"),
    *(
        _row("intensity", "fixed", {"value": 1}, _INTENSITY, group_id=g, service_id="S-SD")
        for g in ("ALL", "G-OLD", "G-MOB", "G-LOW")
    ),
    # Mean duration of service (OQ-25): home care lasts months, a desk appointment one week.
    *(
        _row(
            "mean_duration",
            "lognormal",
            {"median": 26, "gsd": 1.5},
            "weeks",
            group_id=g,
            service_id="S-HC",
        )
        for g in ("ALL", "G-OLD", "G-MOB", "G-LOW")
    ),
    *(
        _row("mean_duration", "fixed", {"value": 1}, "weeks", group_id=g, service_id="S-SD")
        for g in ("ALL", "G-OLD", "G-MOB", "G-LOW")
    ),
    # Cut-off T0 per mode, with one group correction as example (OQ-3, R9).
    _row("t0", "pert", _pert(20, 30, 40), "minutes", mode="walk"),
    _row(
        "t0",
        "pert",
        _pert(15, 20, 30),
        "minutes",
        mode="walk",
        group_id="G-OLD",
        note="placeholder: group correction",
    ),
    _row("t0", "pert", _pert(20, 30, 45), "minutes", mode="car"),
    # Home-care staff walk or drive to clients, whichever is faster; T0 per mode (R12, OQ-52).
    _row("t0_staff", "pert", _pert(15, 20, 30), "minutes", mode="walk", service_id="S-HC"),
    _row("t0_staff", "pert", _pert(20, 30, 40), "minutes", mode="car", service_id="S-HC"),
    # Car access: a national share for everyone, an area share for older people in M-A, and a
    # national share for the other two groups (OQ-5). A group without its own row is not
    # computed (ADR 0021); older people therefore have no result in the buffer municipality M-B.
    _row(
        "car_access_share",
        "beta",
        {"alpha": 280, "beta": 120},
        "share",
        group_id="ALL",
        level="national",
    ),
    _row(
        "car_access_share",
        "beta",
        {"alpha": 140, "beta": 260},
        "share",
        group_id="G-OLD",
        area_id="M-A",
        level="area",
    ),
    _row(
        "car_access_share",
        "beta",
        {"alpha": 120, "beta": 280},
        "share",
        group_id="G-MOB",
        level="national",
    ),
    _row(
        "car_access_share",
        "beta",
        {"alpha": 200, "beta": 200},
        "share",
        group_id="G-LOW",
        level="national",
    ),
    # Productivity per capacity component (OQ-42).
    _row(
        "productivity",
        "pert",
        _pert(0.7, 0.8, 0.9),
        "service units per staff hour",
        service_id="S-HC",
        component="staff_hours",
        level="expert",
    ),
    _row(
        "productivity",
        "pert",
        _pert(1.5, 2, 2.5),
        "service units per staff hour",
        service_id="S-SD",
        component="staff_hours",
        level="expert",
    ),
    _row(
        "productivity",
        "lognormal",
        {"median": 2, "gsd": 1.2},
        "service units per opening hour",
        service_id="S-SD",
        component="opening_hours",
        level="regulatory",
    ),
    # Availability in a typical week (OQ-42): every facility, and one facility row as example.
    _row("availability", "pert", _pert(0.8, 0.9, 0.95), "share", level="expert"),
    _row(
        "availability",
        "pert",
        _pert(0.6, 0.75, 0.85),
        "share",
        facility_id="F2",
        level="facility_data",
    ),
]

# Service configuration (R12, R15): who travels, the visit length in minutes (public transport
# looks for a return after it, OQ-52), the capacity components.
SERVICE_CONFIG_COLUMNS = (
    "service_id",
    "who_travels",
    "visit_length_min",
    "uses_places",
    "uses_staff_hours",
    "uses_opening_hours",
)
SERVICE_CONFIG = [
    ("S-HC", "staff", "60", "false", "true", "false"),
    ("S-SD", "residents", "30", "false", "true", "true"),
]

FACILITIES = [
    # id, name, type, municipality, role, node, (x, y) km
    ("F1", "Community centre 1 (fictional)", "community_centre", "M-A", "core", "N-F1", (3, 1.5)),
    ("F2", "Service desk 2 (fictional)", "service_desk", "M-A", "core", "N-F2", (5, 2.5)),
    ("F3", "Care office 3 (fictional)", "care_office", "M-A", "core", "N-F3", (1, 0.5)),
    ("F4", "Community centre 4 (fictional)", "community_centre", "M-B", "buffer", "N-F4", (6.5, 1)),
]

# Placeholder capacity inputs per facility and service: places, staff, throughput.
FACILITY_SERVICES = [
    ("F1", "S-HC", 20, 4, 100),
    ("F1", "S-SD", 10, 2, 120),
    ("F2", "S-SD", 8, 2, 100),
    ("F3", "S-HC", 12, 3, 70),
    ("F4", "S-HC", 15, 3, 80),
    ("F4", "S-SD", 6, 1, 60),
]

# Placeholder capacity fields per facility and service (OQ-42, Spec 01 §4.1, R15-R18):
# staff hours per week, opening hours (weekly pattern, OQ-39), optional declared maximum per
# week, and the source-ladder level of places, staff (persons and hours), opening hours and the
# declared maximum: declared (by the municipality), facility_data, regulatory, expert.
# ``throughput`` above is the number of services actually delivered in a typical week: a check,
# never capacity (R18). With the most likely productivities of the parameter set, only F2 /
# S-SD delivers more than the bottleneck rule allows: min(45 h x 2, 50 h x 2) = 90 < 100.
# Values chosen so that every gap state occurs in the demo draws (#219; DP-001).
FACILITY_CAPACITY_COLUMNS = (
    "staff_hours_week",
    "opening_hours",
    "declared_max_week",
    "places_source",
    "staff_source",
    "hours_source",
    "declared_source",
)
FACILITY_CAPACITY = {
    ("F1", "S-HC"): (130, "Mo-Fr 08:00-16:00", None, "facility_data", "facility_data", "facility_data", ""),
    ("F1", "S-SD"): (70, "Mo-Fr 08:00-20:00", None, "facility_data", "facility_data", "facility_data", ""),
    ("F2", "S-SD"): (45, "Mo-Fr 08:00-18:00", None, "regulatory", "facility_data", "facility_data", ""),
    ("F3", "S-HC"): (90, "Mo-Fr 08:00-15:00", None, "expert", "regulatory", "facility_data", ""),
    ("F4", "S-HC"): (105, "Mo-Sa 08:00-16:00", 140, "facility_data", "facility_data", "facility_data", "regulatory"),
    ("F4", "S-SD"): (55, "Mo-Fr 08:00-18:00", None, "facility_data", "expert", "facility_data", ""),
}


def facility_service_rows(
    rows: Iterable[tuple[str, str, float, float, float]],
) -> list[tuple[object, ...]]:
    """Rows of ``facility_services.csv``: the capacity inputs, then the OQ-42 fields."""
    out: list[tuple[object, ...]] = []
    for fid, sid, places, staff, throughput in rows:
        hours, opening, declared, *sources = FACILITY_CAPACITY[(fid, sid)]
        out.append((fid, sid, places, staff, throughput, hours, opening, "" if declared is None else declared, *sources))
    return out


FACILITY_SERVICE_COLUMNS = ["facility_id", "service_id", "places", "staff", "throughput", *FACILITY_CAPACITY_COLUMNS]

# Edges, drawn from the first node to the second: id, from, to, length in metres, closable.
# Time per mode is length × MIN_PER_KM, the same in both directions, except as DIRECTED says.
EDGES = [
    ("E01", "N-A1", "N-A2", 2000, False),
    ("E02", "N-A2", "N-A3", 2000, True),  # closed in the reference scenario
    ("E03", "N-A3", "N-F4", 1500, False),  # crosses the municipal boundary at x = 6 km
    ("E04", "N-F4", "N-B1", 500, False),
    ("E05", "N-A5", "N-A6", 2000, False),
    ("E06", "N-A6", "N-B2", 2000, False),
    ("E07", "N-A2", "N-F1", 500, False),
    ("E08", "N-F1", "N-A5", 1500, False),
    ("E09", "N-A3", "N-F2", 1500, False),
    # E10 winds up the slope from F2 to A6 (40 m in 900 m); E14 is a straight flight of steps
    # between the same places, for people on foot only (#63; OQ-36).
    ("E10", "N-F2", "N-A6", 900, False),
    ("E11", "N-B1", "N-B2", 2000, False),
    ("E12", "N-A1", "N-F3", 500, False),
    # A4 is badly connected: its only link is a winding road. The length attribute is
    # authoritative; the straight line between the two nodes is shorter.
    ("E13", "N-A4", "N-A5", 5000, False),
    ("E14", "N-F2", "N-A6", 500, False),
    # A local road up to the hamlet of A5 (a dead end, so no unit-to-facility path uses it;
    # 1.2 km for 0.92 km of straight line, #193).
    ("E15", "N-A5", "N-A5-H", 1200, False),
]

# Settlements (OQ-51, R13a; #193): every unit has the residential parts its people live in, each
# with an origin (a point on its surface, linked to a network node) and its share of the unit's
# residents (ποσοστό κατοίκων); shares of a unit sum to 1. Unit A5 has a central village (80 %)
# around its node and a hamlet (20 %) in its north-west corner, 1.2 km up a local road: on foot
# the village reaches the desk F1 in 18 min, the hamlet in 32.4 min, beyond the 30 min T0.
# (origin id, unit, name, node, x_km, y_km, share, residential box in km)
SETTLEMENTS = [
    ("A1-1", "A1", "Settlement A1 (fictional)", "N-A1", 1.0, 1.0, 1.0, (0.7, 0.7, 1.3, 1.3)),
    ("A2-1", "A2", "Settlement A2 (fictional)", "N-A2", 3.0, 1.0, 1.0, (2.7, 0.7, 3.3, 1.3)),
    ("A3-1", "A3", "Settlement A3 (fictional)", "N-A3", 5.0, 1.0, 1.0, (4.7, 0.7, 5.3, 1.3)),
    ("A4-1", "A4", "Settlement A4 (fictional)", "N-A4", 1.0, 3.0, 1.0, (0.7, 2.7, 1.3, 3.3)),
    ("A5-1", "A5", "Central village A5 (fictional)", "N-A5", 3.0, 3.0, 0.8, (2.7, 2.7, 3.4, 3.3)),
    ("A5-2", "A5", "Hamlet A5 (fictional)", "N-A5-H", 2.4, 3.7, 0.2, (2.2, 3.55, 2.6, 3.85)),
    ("A6-1", "A6", "Settlement A6 (fictional)", "N-A6", 5.0, 3.0, 1.0, (4.7, 2.7, 5.3, 3.3)),
    ("B1-1", "B1", "Settlement B1 (fictional)", "N-B1", 7.0, 1.0, 1.0, (6.7, 0.7, 7.3, 1.3)),
    ("B2-1", "B2", "Settlement B2 (fictional)", "N-B2", 7.0, 3.0, 1.0, (6.7, 2.7, 7.3, 3.3)),
]

# Direction (ADR 0024), only to exercise the package format; no method behind the values.
# (edge, mode) → (minutes from → to, minutes to → from); None: that way cannot be travelled.
# E11 is one-way for cars against its drawing order (only N-B2 → N-B1). Walking E04 takes
# longer from N-F4 to N-B1 than back (a synthetic value, not a slope model: OQ-36 is open).
# Both sit in the buffer away from every unit → facility shortest path, so the times towards
# the facilities stay as before; the times from the facilities (staff travel) change.
DIRECTED: dict[tuple[str, str], tuple[float | None, float | None]] = {
    ("E11", "car"): (None, 4.0),
    ("E04", "walk"): (9.0, 6.0),
    ("E14", "car"): (None, None),  # steps: no car either way
}


# Elevation of every node in metres (placeholders, OQ-36; schema 2.1 ``elevation_m``): the land
# rises to the north, with a hill at A4. F2 lies 40 m below A6: the steps E14 climb it in 500 m
# (8 %), the road E10 in 900 m.
ELEVATION_M = {
    "N-A1": 40,
    "N-A2": 55,
    "N-A3": 70,
    "N-A4": 260,
    "N-A5": 110,
    "N-A6": 125,
    "N-B1": 90,
    "N-B2": 140,
    "N-F1": 75,
    "N-F2": 85,
    "N-F3": 45,
    "N-F4": 80,
    "N-A5-H": 150,
}

# Flights of steps (OQ-36, R13; schema 2.1 ``steps``): impassable for the mobility-limited group
# once the model uses them (#92). E14 is a stairway for people on foot from F2 up to A6, next to
# the winding road E10.
STEPS = {("E14", "walk")}
STEPS_AVOIDED = "steps_avoided"
"""Hand-check scenario: walking with the steps edges closed, as the mobility-limited group will."""


def edge_times(eid: str, mode: str, length: float) -> tuple[float | None, float | None]:
    """Return the minutes of edge ``eid`` by ``mode``: (from → to, to → from)."""
    same = length / KM * MIN_PER_KM[mode]
    return DIRECTED.get((eid, mode), (same, same))


SCENARIO = {
    "schema": "solidaritynode-scenario/0.1-draft",
    "id": "C-DEMO-REF",
    "version": 1,
    "name": "Demo reference disruption (synthetic)",
    "kind": "disruption",
    "description": (
        "Synthetic disruption for testing mechanics: facility F1 at severity 0.5 and edge "
        "E02 closed for all modes. Not an OQ-16 reference level (minor, moderate, severe)."
    ),
    "facility_severities": {"F1": 0.5},
    "network_disruption": {"modes": ["walk", "car"], "affected_link_ids": ["E02"]},
    "interventions": [],
    "rationing": "uniform",
    "reference_level": None,
}


# --- Geometry encoding (GeoPackage binary = GP header + little-endian WKB) ------------------


def _xy(x_km: float, y_km: float) -> tuple[float, float]:
    return X0 + x_km * KM, Y0 + y_km * KM


def _wkb_point(x: float, y: float) -> bytes:
    return struct.pack("<BIdd", 1, 1, x, y)


def _wkb_polygon(ring: Sequence[tuple[float, float]]) -> bytes:
    out = struct.pack("<BII", 1, 3, 1) + struct.pack("<I", len(ring))
    return out + b"".join(struct.pack("<dd", x, y) for x, y in ring)


def _gpkg_blob(wkb: bytes, envelope: tuple[float, float, float, float] | None) -> bytes:
    flags = 0b0000_0001 | ((1 if envelope else 0) << 1)
    head = b"GP" + bytes([0, flags]) + struct.pack("<i", SRID)
    if envelope:
        head += struct.pack("<dddd", *envelope)
    return head + wkb


def _square(box: tuple[float, float, float, float]) -> tuple[bytes, tuple[float, ...]]:
    x0, y0 = _xy(box[0], box[1])
    x1, y1 = _xy(box[2], box[3])
    ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    env = (x0, x1, y0, y1)
    return _gpkg_blob(_wkb_polygon(ring), env), env


def _point(x_km: float, y_km: float) -> tuple[bytes, tuple[float, ...]]:
    x, y = _xy(x_km, y_km)
    return _gpkg_blob(_wkb_point(x, y), None), (x, x, y, y)


# --- GeoPackage writer -----------------------------------------------------------------------


WGS84 = Srs(
    "WGS 84 geodetic",
    4326,
    "EPSG",
    4326,
    'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563,'
    'AUTHORITY["EPSG","7030"]],AUTHORITY["EPSG","6326"]],PRIMEM["Greenwich",0,'
    'AUTHORITY["EPSG","8901"]],UNIT["degree",0.0174532925199433,'
    'AUTHORITY["EPSG","9122"]],AUTHORITY["EPSG","4326"]]',
)
GREEK_GRID = Srs("GGRS87 / Greek Grid", SRID, "EPSG", SRID, SRS_WKT)


def write_gpkg(path: Path) -> None:
    """Write the spatial layers to a GeoPackage at ``path``."""
    lifecycle = [("quality", "TEXT"), ("valid_from", "DATE"), ("valid_to", "DATE")]
    layers = [
        (
            "municipalities",
            "POLYGON",
            SRID,
            "Fictional municipalities: M-A study (core), M-B neighbour (buffer)",
            [("municipality_id", "TEXT NOT NULL UNIQUE"), ("name", "TEXT"), ("role", "TEXT")],
            ((_square(box), (mid, name, role)) for mid, name, role, box in MUNICIPALITIES),
        ),
        (
            "spatial_units",
            "POLYGON",
            SRID,
            "Fictional spatial units i (6 core in M-A, 2 buffer in M-B)",
            [
                ("unit_id", "TEXT NOT NULL UNIQUE"),
                ("name", "TEXT"),
                ("municipality_id", "TEXT"),
                ("role", "TEXT"),
                *lifecycle,
            ],
            (
                (_square(box), (uid, f"Unit {uid} (fictional)", mid, role, "synthetic", VALID_FROM, None))
                for uid, mid, role, box in UNITS
            ),
        ),
        (
            "unit_centroids",
            "POINT",
            SRID,
            "Population centroid of each spatial unit and its network node",
            [("unit_id", "TEXT NOT NULL UNIQUE"), ("node_id", "TEXT")],
            (
                (_point((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), (uid, f"N-{uid}"))
                for uid, _, _, b in UNITS
            ),
        ),
        (
            "facilities",
            "POINT",
            SRID,
            "Fictional facilities f (F4 lies in the buffer municipality near the boundary)",
            [
                ("facility_id", "TEXT NOT NULL UNIQUE"),
                ("name", "TEXT"),
                ("facility_type", "TEXT"),
                ("municipality_id", "TEXT"),
                ("role", "TEXT"),
                ("node_id", "TEXT"),
                *lifecycle,
            ],
            (
                (_point(*xy), (fid, name, ftype, mid, role, node, "synthetic", VALID_FROM, None))
                for fid, name, ftype, mid, role, node, xy in FACILITIES
            ),
        ),
        (
            "residential_areas",
            "POLYGON",
            SRID,
            "Residential parts of the spatial units, one per settlement (OQ-51; #193, #210)",
            [("area_id", "TEXT NOT NULL UNIQUE"), ("unit_id", "TEXT"), ("name", "TEXT")],
            (
                (_square(box), (oid, uid, name))
                for oid, uid, name, _, _, _, _, box in SETTLEMENTS
            ),
        ),
        (
            "origins",
            "POINT",
            SRID,
            "Origin of each settlement, its network node and its share of the unit's residents",
            [
                ("origin_id", "TEXT NOT NULL UNIQUE"),
                ("unit_id", "TEXT"),
                ("name", "TEXT"),
                ("node_id", "TEXT"),
                ("population_share", "REAL"),
            ],
            (
                (_point(x, y), (oid, uid, name, node, share))
                for oid, uid, name, node, x, y, share, _ in SETTLEMENTS
            ),
        ),
    ]
    write_geopackage(path, [WGS84, GREEK_GRID], layers, f"{GENERATED}T00:00:00.000Z")


# --- Network and hand-check table ----------------------------------------------------------


def nodes() -> list[tuple[str, float, float, str]]:
    """Return ``(node_id, x, y, kind)`` for every network node (x, y in EPSG:2100 metres)."""
    out = []
    for uid, _, _, b in UNITS:
        out.append((f"N-{uid}", *_xy((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), "unit_centroid"))
    for _, _, _, _, _, node, xy in FACILITIES:
        out.append((node, *_xy(*xy), "facility"))
    for _, _, _, node, x, y, *_ in SETTLEMENTS:
        if node not in {n for n, *_ in out}:
            out.append((node, *_xy(x, y), "settlement"))
    return out


def _dijkstra(
    adjacency: dict[str, list[tuple[str, float]]], source: str
) -> dict[str, tuple[float, list[str]]]:
    best: dict[str, tuple[float, list[str]]] = {}
    heap: list[tuple[float, str, list[str]]] = [(0.0, source, [source])]
    while heap:
        dist, node, path = heapq.heappop(heap)
        if node in best:
            continue
        best[node] = (dist, path)
        for nxt, w in adjacency.get(node, []):
            if nxt not in best:
                heapq.heappush(heap, (dist + w, nxt, [*path, nxt]))
    return best


def shortest_times(
    mode: str, closed: frozenset[str], direction: str = "to_facility"
) -> dict[str, dict[str, tuple[float, list[str]]]]:
    """Dijkstra on the directed network (ADR 0024).

    ``to_facility``: from every unit centroid, ``{unit node: {node: (minutes, path)}}``.
    ``from_facility``: from every facility node, ``{facility node: {node: (minutes, path)}}``.
    """
    adjacency: dict[str, list[tuple[str, float]]] = {}
    for eid, a, b, length, _ in EDGES:
        if eid in closed:
            continue
        there, back = edge_times(eid, mode, length)
        if there is not None:
            adjacency.setdefault(a, []).append((b, there))
        if back is not None:
            adjacency.setdefault(b, []).append((a, back))
    if direction == "to_facility":
        return {f"N-{uid}": _dijkstra(adjacency, f"N-{uid}") for uid, *_ in UNITS}
    return {node: _dijkstra(adjacency, node) for *_, node, _ in FACILITIES}


def _write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _fmt(value: float) -> str:
    return f"{value:g}"


def write_tables(out: Path) -> None:
    """Write all CSV tables and the scenario JSON."""
    _write_csv(out / "groups.csv", ["group_id", "name", "definition_rule"], GROUPS)
    _write_csv(
        out / "population.csv",
        ["unit_id", "group_id", "population"],
        (
            (uid, gid, POPULATION[uid][k])
            for uid, *_ in UNITS
            for k, (gid, _, _) in enumerate(GROUPS)
        ),
    )
    _write_csv(
        out / "total_population.csv",
        ["unit_id", "population"],
        ((uid, TOTAL_POPULATION[uid]) for uid, *_ in UNITS),
    )
    (out / "parameters").mkdir(exist_ok=True)
    _write_csv(out / "parameters" / "values.csv", PARAMETER_COLUMNS, PARAMETER_VALUES)
    _write_csv(out / "parameters" / "services.csv", SERVICE_CONFIG_COLUMNS, SERVICE_CONFIG)
    _write_csv(
        out / "services.csv",
        ["service_id", "name", "service_unit", "max_acceptable_wait"],
        SERVICES,
    )
    _write_csv(
        out / "facility_services.csv",
        FACILITY_SERVICE_COLUMNS,
        facility_service_rows(FACILITY_SERVICES),
    )
    _write_csv(
        out / "network_nodes.csv",
        ["node_id", "x", "y", "kind", "elevation_m"],
        ((n, _fmt(x), _fmt(y), kind, ELEVATION_M[n]) for n, x, y, kind in nodes()),
    )
    _write_csv(
        out / "network_edges.csv",
        [
            "edge_id",
            "mode",
            "from_node_id",
            "to_node_id",
            "length_m",
            "travel_time_min",
            "travel_time_tf_min",
            "closable",
            "steps",
        ],
        (
            (
                eid,
                mode,
                a,
                b,
                length,
                *("" if t is None else _fmt(t) for t in edge_times(eid, mode, length)),
                str(closable).lower(),
                str((eid, mode) in STEPS).lower(),
            )
            for mode in MIN_PER_KM
            for eid, a, b, length, closable in EDGES
        ),
    )
    closed = frozenset(SCENARIO["network_disruption"]["affected_link_ids"])  # type: ignore[index]
    steps = frozenset(eid for eid, mode in STEPS if mode == "walk")
    rows = []
    for direction in ("to_facility", "from_facility"):
        for scenario_id, closed_edges, modes in (
            ("baseline", frozenset(), MIN_PER_KM),
            (SCENARIO["id"], closed, MIN_PER_KM),
            (STEPS_AVOIDED, steps, ("walk",)),
        ):
            for mode in modes:
                table = shortest_times(mode, closed_edges, direction)
                for uid, *_ in UNITS:
                    for fid, *_, node, _ in FACILITIES:
                        start, end = (f"N-{uid}", node)
                        if direction == "from_facility":
                            start, end = end, start
                        minutes, path = table[start][end]
                        rows.append(
                            (scenario_id, mode, direction, uid, fid, _fmt(minutes), " > ".join(path))
                        )
    _write_csv(
        out / "hand_check_travel_times.csv",
        ["scenario_id", "mode", "direction", "unit_id", "facility_id", "travel_time_min", "path"],
        rows,
    )
    (out / "scenarios").mkdir(exist_ok=True)
    (out / "scenarios" / f"{SCENARIO['id']}.json").write_text(
        json.dumps(SCENARIO, indent=2) + "\n", encoding="utf-8"
    )


def write_manifest(out: Path) -> None:
    """Write ``manifest.json`` (draft data-package format, ADR 0013) with checksums."""
    # hub/ is a separate dataset (synthetic hub sources, DP-005) with its own metadata.
    files = sorted(
        p
        for p in out.rglob("*")
        if p.is_file()
        and p.name not in {"manifest.json", "README.md"}
        and p.relative_to(out).parts[0] != "hub"
    )
    manifest = {
        "format": "solidaritynode-data-package",
        "format_version": "0.1-draft",
        "package_id": "demo-synthetic",
        "version": PACKAGE_VERSION,
        "created": GENERATED,
        "synthetic": True,
        "description": "Synthetic demo dataset for tests and UAT. Placeholder values only; "
        "never read them as research parameters.",
        "crs": f"EPSG:{SRID}",
        "study_area": {
            "core_municipalities": ["M-A"],
            "buffer_municipalities": ["M-B"],
            "buffer_rule": "whole neighbouring municipality (demo only; OQ-28 is open)",
        },
        "coverage": {
            m: {layer: "synthetic" for layer in ("boundaries", "population", "facilities", "network")}
            for m in ("M-A", "M-B")
        },
        "processing_notes": ["DP-001"],
        "provenance": "Generated by scripts/generate_demo_data.py (standard library, no randomness).",
        "licence": "AGPL-3.0-or-later (synthetic data, part of the repository)",
        "changelog": [{"version": PACKAGE_VERSION, "date": GENERATED, "changes": "Initial demo dataset."}],
        "files": [
            {
                "path": p.relative_to(out).as_posix(),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "bytes": p.stat().st_size,
            }
            for p in files
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    """Regenerate the demo dataset."""
    OUT.mkdir(parents=True, exist_ok=True)
    write_gpkg(OUT / "demo.gpkg")
    write_tables(OUT)
    write_manifest(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
