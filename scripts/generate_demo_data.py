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
import math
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
    "zone_type",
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
    # Public transport: T0 of the round trip, outward plus return with their waiting (OQ-52 point
    # 2 and 6); for the staff as well (point 7). Used once the model reads timetables (#94).
    _row("t0", "pert", _pert(60, 90, 120), "minutes", mode="public_transport"),
    _row(
        "t0_staff",
        "pert",
        _pert(45, 60, 90),
        "minutes",
        mode="public_transport",
        service_id="S-HC",
    ),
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
    # Traffic on car times and parking per car trip, by zone type (OQ-53, OQ-54; #208). The
    # model reads them from #204; until then they are drawn and stored, never applied.
    _row("traffic_factor", "pert", _pert(1.15, 1.3, 1.6), "factor", zone_type="urban"),
    _row("traffic_factor", "pert", _pert(1.05, 1.1, 1.25), "factor", zone_type="peri_urban"),
    _row("traffic_factor", "pert", _pert(1.0, 1.02, 1.1), "factor", zone_type="rural"),
    _row("parking_min", "pert", _pert(2, 5, 10), "minutes per car trip", zone_type="urban"),
    _row("parking_min", "pert", _pert(1, 2, 4), "minutes per car trip", zone_type="peri_urban"),
    _row("parking_min", "pert", _pert(0, 1, 2), "minutes per car trip", zone_type="rural"),
    # OQ-45 (amended 2026-12-16): expert ranges are widened at the draw by this factor
    # (McKenzie et al. 2008), and a facility input given by an expert is drawn ±50 % (90 %).
    _row(
        "expert_widening",
        "fixed",
        {"value": 2.4},
        "factor",
        note="placeholder; OQ-45 provisional, McKenzie et al. 2008",
    ),
    _row(
        "width_expert",
        "fixed",
        {"value": 0.5},
        "share",
        note="placeholder; OQ-45 provisional width of an expert's facility input",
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
# These are the only opening hours of the demo: a facility is open whenever one of its services is
# (``facility_hours``, #278). F1 is the nearest facility for home care from unit A3 and closes at
# 20:00, F3 at 21:00, so in the evening F3 is suggested (find a service, #239, UAT). Opening hours
# are no capacity component of home care (SERVICE_CONFIG), so its hours do not change the results.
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
    ("F1", "S-HC"): (
        130,
        "Mo-Fr 08:00-20:00; Sa 09:00-13:00",
        None,
        "facility_data",
        "facility_data",
        "facility_data",
        "",
    ),
    ("F1", "S-SD"): (
        70,
        "Mo-Fr 08:00-20:00",
        None,
        "facility_data",
        "facility_data",
        "facility_data",
        "",
    ),
    ("F2", "S-SD"): (
        45,
        "Mo-Fr 08:00-18:00",
        None,
        "regulatory",
        "facility_data",
        "facility_data",
        "",
    ),
    ("F3", "S-HC"): (90, "Mo-Fr 14:00-21:00", None, "expert", "regulatory", "facility_data", ""),
    ("F4", "S-HC"): (
        105,
        "Mo-Sa 08:00-16:00",
        140,
        "facility_data",
        "facility_data",
        "facility_data",
        "regulatory",
    ),
    ("F4", "S-SD"): (55, "Mo-Fr 08:00-18:00", None, "facility_data", "expert", "facility_data", ""),
}


def facility_service_rows(
    rows: Iterable[tuple[str, str, float, float, float]],
) -> list[tuple[object, ...]]:
    """Rows of ``facility_services.csv``: the capacity inputs, then the OQ-42 fields."""
    out: list[tuple[object, ...]] = []
    for fid, sid, places, staff, throughput in rows:
        hours, opening, declared, *sources = FACILITY_CAPACITY[(fid, sid)]
        out.append(
            (
                fid,
                sid,
                places,
                staff,
                throughput,
                hours,
                opening,
                "" if declared is None else declared,
                *sources,
            )
        )
    return out


FACILITY_SERVICE_COLUMNS = [
    "facility_id",
    "service_id",
    "places",
    "staff",
    "throughput",
    *FACILITY_CAPACITY_COLUMNS,
]

# Zone types for traffic and parking (OQ-53, OQ-54; #208): polygons of one type each, cut at
# the municipal boundary. The town lies on the plain in the south of M-A (A1-A3 with F1 and
# F3), its villages on the slopes to the north (A4-A6 with F2 and the hamlet of A5), and the
# neighbour M-B is countryside. (zone id, municipality, zone type, box in km)
ZONE_TYPES = ("urban", "peri_urban", "rural")
ZONES = [
    ("Z-A-URBAN", "M-A", "urban", (0, 0, 6, 2)),
    ("Z-A-PERI", "M-A", "peri_urban", (0, 2, 6, 4)),
    ("Z-B-RURAL", "M-B", "rural", (6, 0, 8, 4)),
]

# Edges, drawn from the first node to the second: id, from, to, length in metres, closable.
# Time per mode is length × MIN_PER_KM, the same in both directions, except as DIRECTED says.
# An edge that crosses a zone boundary is split there, and each part lies in one zone (OQ-53):
# E03, E06, E08 and E09 are straight, so each part keeps its share of the length.
EDGES = [
    ("E01", "N-A1", "N-A2", 2000, False),
    ("E02", "N-A2", "N-A3", 2000, True),  # closed in the reference scenario
    # A3 to F4 crosses the municipal boundary at x = 6 km, where town meets countryside.
    ("E03a", "N-A3", "N-Z03", 1000, False),
    ("E03b", "N-Z03", "N-F4", 500, False),
    ("E04", "N-F4", "N-B1", 500, False),
    ("E05", "N-A5", "N-A6", 2000, False),
    ("E06a", "N-A6", "N-Z06", 1000, False),
    ("E06b", "N-Z06", "N-B2", 1000, False),
    ("E07", "N-A2", "N-F1", 500, False),
    # F1 to A5 and A3 to F2 leave the town at y = 2 km.
    ("E08a", "N-F1", "N-Z08", 500, False),
    ("E08b", "N-Z08", "N-A5", 1000, False),
    ("E09a", "N-A3", "N-Z09", 1000, False),
    ("E09b", "N-Z09", "N-F2", 500, False),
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

# Nodes where an edge crosses a zone boundary (#208): (node, x_km, y_km).
ZONE_BOUNDARY_NODES = [
    ("N-Z03", 6.0, 1.0),
    ("N-Z06", 6.0, 3.0),
    ("N-Z08", 3.0, 2.0),
    ("N-Z09", 5.0, 2.0),
]

# Settlements (OQ-51, R13a; #193): every unit has the residential parts its people live in, each
# with an origin (a point on its surface, linked to a network node) and its share of the unit's
# residents (ποσοστό κατοίκων); shares of a unit sum to 1. Unit A5 has a central village (80 %)
# around its node and a hamlet (20 %) in its north-west corner, 1.2 km up a local road: on foot
# the village is 18.1 min from the desk F1 (mean of both ways, OQ-36) and the hamlet 32.6 min,
# beyond the 30 min T0.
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
# E11 is one-way for cars against its drawing order (only N-B2 → N-B1); it sits in the buffer.
# Walking times are for flat ground, the same both ways: the slope is added to them (OQ-36, #93).
DIRECTED: dict[tuple[str, str], tuple[float | None, float | None]] = {
    ("E11", "car"): (None, 4.0),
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
    # On the straight edges they split, by the share of the length (#208).
    "N-Z03": 77,
    "N-Z06": 133,
    "N-Z08": 87,
    "N-Z09": 80,
}

# Flights of steps (OQ-36, R13; schema 2.1 ``steps``): impassable for the mobility-limited group
# once the model uses them (#92). E14 is a stairway for people on foot from F2 up to A6, next to
# the winding road E10.
STEPS = {("E14", "walk")}
STEPS_AVOIDED = "steps_avoided"
"""Hand-check scenario: walking with the steps edges closed, as the mobility-limited group will."""


# --- Public transport (OQ-52, R11; #64) -------------------------------------------------------
# A GTFS subset (stops, routes, trips, stop_times, calendar) for two fictional bus lines, and the
# link of every stop to the walking network used by the hand checks. All times are placeholders.
#
# Line 1, the town bus: A1 – A2 – community centre F1, every 30 minutes on weekdays and every
# hour on Saturday mornings. Line 2, the village bus (like a rural KTEL line): from the hill
# village A4 down through A5 and A6 to the service desk F2 and the town A3, on Monday,
# Wednesday and Friday only: down at 07:30 and 10:00, back up at 11:00 and 13:30.
GTFS_AGENCY = ("DEMO-BUS", "Demo bus operator (fictional)", "https://example.org/", "Europe/Athens")
# stop id, name, linked walking node, walking minutes between stop and node, offset in km from
# the node (the stop lies walk_min / 12 km away, so the link fits the walking speed). The node and
# the minutes are the convention of the hand-checked round trips only (transit_stop_links.csv,
# DP-001); packages carry the position, from which the model computes the walk (OQ-59, #94).
TRANSIT_STOPS = [
    ("ST-A1", "A1 square (fictional)", "N-A1", 1, (0.0, -1 / 12)),
    ("ST-A2", "A2 (fictional)", "N-A2", 1, (0.0, -1 / 12)),
    ("ST-F1", "Community centre 1 (fictional)", "N-F1", 1, (0.0, -1 / 12)),
    # The village bus stops on the road below A4, not in the village: 250 m, 3 minutes on foot.
    ("ST-A4", "A4 crossroads (fictional)", "N-A4", 3, (0.25, 0.0)),
    ("ST-A5", "A5 village (fictional)", "N-A5", 1, (0.0, -1 / 12)),
    ("ST-A6", "A6 (fictional)", "N-A6", 1, (0.0, -1 / 12)),
    ("ST-F2", "Service desk 2 (fictional)", "N-F2", 1, (-1 / 12, 0.0)),
    ("ST-A3", "A3 (fictional)", "N-A3", 1, (0.0, -1 / 12)),
]
# calendar: service id → days it runs (Mo … Su as 1/0)
TRANSIT_CALENDAR = {
    "WD": (1, 1, 1, 1, 1, 0, 0),
    "SA": (0, 0, 0, 0, 0, 1, 0),
    "MWF": (1, 0, 1, 0, 1, 0, 0),
}
CALENDAR_DATES = ("20260101", "20261231")
# route id, short name, long name
TRANSIT_ROUTES = [
    ("L1", "1", "A1 – A2 – Community centre 1 (fictional)"),
    ("L2", "2", "A4 – A5 – A6 – Service desk 2 – A3 (fictional)"),
]
# Stop patterns: (route, direction id, headsign, [(stop, minutes after the first stop)]). The
# riding minutes follow the roads: E01 2 km in 6, E07 0.5 km in 2; E13 (5 km, winding) in 12,
# E05 2 km in 5, E10 0.9 km in 3, E09a and E09b 1.5 km in 4.
_PATTERNS = {
    ("L1", 0): ("Community centre 1", [("ST-A1", 0), ("ST-A2", 6), ("ST-F1", 8)]),
    ("L1", 1): ("A1", [("ST-F1", 0), ("ST-A2", 2), ("ST-A1", 8)]),
    ("L2", 0): ("A3", [("ST-A4", 0), ("ST-A5", 12), ("ST-A6", 17), ("ST-F2", 20), ("ST-A3", 24)]),
    ("L2", 1): ("A4", [("ST-A3", 0), ("ST-F2", 4), ("ST-A6", 7), ("ST-A5", 12), ("ST-A4", 24)]),
}


def _every(first: str, last: str, step: int) -> list[str]:
    start, end = (int(t[:2]) * 60 + int(t[3:]) for t in (first, last))
    return [f"{m // 60:02d}:{m % 60:02d}" for m in range(start, end + 1, step)]


# Trips: (route, direction, calendar, first departure)
TRANSIT_TRIPS = [
    *(("L1", 0, "WD", t) for t in _every("07:00", "19:00", 30)),
    *(("L1", 1, "WD", t) for t in _every("07:15", "19:15", 30)),
    *(("L1", 0, "SA", t) for t in _every("08:00", "13:00", 60)),
    *(("L1", 1, "SA", t) for t in _every("08:15", "13:15", 60)),
    *(("L2", 0, "MWF", t) for t in ("07:30", "10:00")),
    *(("L2", 1, "MWF", t) for t in ("11:00", "13:30")),
]
# Hand-check cases (OQ-52): (unit, facility, service). A1 → F1: frequent buses both ways, but
# the last bus back leaves F1 at 19:15 while the desk is open until 20:00, so at the last two
# examined times there is no return. A4 → F2: two buses a day on three days a week; early in the
# morning the return is hours after the visit, after 13:03 there is none, and on Tuesday and
# Thursday no bus runs.
TRANSIT_CASES = [("A1", "F1", "S-SD"), ("A4", "F2", "S-SD")]
TRANSIT_STEP_MIN = 30  # examined times: a run setting, 30 minutes by default (OQ-52 point 1)


def trip_rows() -> list[tuple[str, str, str, int, str, list[tuple[str, int]]]]:
    """Return ``(trip_id, route, calendar, direction, headsign, [(stop, minute of day)])``."""
    out = []
    for route, direction, calendar, first in TRANSIT_TRIPS:
        headsign, pattern = _PATTERNS[(route, direction)]
        start = int(first[:2]) * 60 + int(first[3:])
        trip = f"{route}-{calendar}-{direction}-{first.replace(':', '')}"
        out.append(
            (trip, route, calendar, direction, headsign, [(s, start + m) for s, m in pattern])
        )
    return out


# Greek Grid (EPSG:2100) to WGS 84 longitude and latitude, for GTFS ``stops.txt``: inverse
# transverse Mercator on GRS 1980, then the datum shift TOWGS84 of the CRS (Snyder 1987, §8).
_A, _F = 6378137.0, 1 / 298.257222101
_A84, _F84 = 6378137.0, 1 / 298.257223563
_TOWGS84 = (-199.87, 74.79, 246.62)


def lon_lat(x: float, y: float) -> tuple[float, float]:
    """Return ``(lon, lat)`` in degrees (WGS 84) of a point in EPSG:2100 metres."""

    e2 = _F * (2 - _F)
    ep2 = e2 / (1 - e2)
    k0, lon0, fe = 0.9996, math.radians(24.0), 500000.0
    m = y / k0
    mu = m / (_A * (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
        + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
        + (151 * e1**3 / 96) * math.sin(6 * mu)
        + (1097 * e1**4 / 512) * math.sin(8 * mu)
    )
    s, c, t = math.sin(phi1), math.cos(phi1), math.tan(phi1)
    c1, t1 = ep2 * c**2, t**2
    n1 = _A / math.sqrt(1 - e2 * s**2)
    r1 = _A * (1 - e2) / (1 - e2 * s**2) ** 1.5
    d = (x - fe) / (n1 * k0)
    lat = phi1 - (n1 * t / r1) * (
        d**2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * ep2) * d**4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * ep2 - 3 * c1**2) * d**6 / 720
    )
    lon = (
        lon0
        + (
            d
            - (1 + 2 * t1 + c1) * d**3 / 6
            + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * ep2 + 24 * t1**2) * d**5 / 120
        )
        / c
    )
    # Datum shift: geodetic → geocentric, + TOWGS84, → geodetic on WGS 84.
    n = _A / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    gx = n * math.cos(lat) * math.cos(lon) + _TOWGS84[0]
    gy = n * math.cos(lat) * math.sin(lon) + _TOWGS84[1]
    gz = n * (1 - e2) * math.sin(lat) + _TOWGS84[2]
    e2w = _F84 * (2 - _F84)
    p = math.hypot(gx, gy)
    lat84 = math.atan2(gz, p * (1 - e2w))
    for _ in range(10):
        nw = _A84 / math.sqrt(1 - e2w * math.sin(lat84) ** 2)
        lat84 = math.atan2(gz + e2w * nw * math.sin(lat84), p)
    return math.degrees(math.atan2(gy, gx)), math.degrees(lat84)


def stop_xy() -> dict[str, tuple[float, float]]:
    """Return the position of every stop in EPSG:2100 metres (its node plus the offset)."""
    node_xy = {n: (x, y) for n, x, y, _ in nodes()}
    return {
        sid: (node_xy[node][0] + dx * KM, node_xy[node][1] + dy * KM)
        for sid, _, node, _, (dx, dy) in TRANSIT_STOPS
    }


def hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def gaussian_weight(t: float, t0: float) -> float:
    """``w(T)`` of OQ-3 (Gaussian, 0 at ``T0``)."""

    if t > t0:
        return 0.0
    edge = math.exp(-0.5)
    return (math.exp(-0.5 * (t / t0) ** 2) - edge) / (1 - edge)


def _service_hours(fid: str, sid: str) -> dict[str, list[tuple[int, int]]]:
    """Opening intervals per day (minutes of the day) of the simple weekly text of a service."""
    names = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
    out: dict[str, list[tuple[int, int]]] = {}
    for rule in FACILITY_CAPACITY[(fid, sid)][1].split("; "):
        span, interval = rule.split(" ")
        first, _, last = span.partition("-")
        start, end = (int(t[:2]) * 60 + int(t[3:]) for t in interval.split("-"))
        for k in range(names.index(first), names.index(last or first) + 1):
            out.setdefault(names[k], []).append((start, end))
    return out


def facility_hours(fid: str) -> dict[str, list[tuple[int, int]]]:
    """Opening intervals per day of a facility: the union of the hours of its services (#278)."""
    out: dict[str, list[tuple[int, int]]] = {}
    for f, sid in FACILITY_CAPACITY:
        if f == fid:
            for day, intervals in _service_hours(f, sid).items():
                out.setdefault(day, []).extend(intervals)
    for day, intervals in out.items():
        merged: list[tuple[int, int]] = []
        for start, end in sorted(intervals):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        out[day] = merged
    return out


def transit_round_trips() -> list[tuple[str, ...]]:
    """Hand-check round trips by public transport (OQ-52), at the central T0 of the parameter set.

    For each case and each examined time ``τ`` of each opening day (from opening to closing
    minus the visit length, every ``TRANSIT_STEP_MIN`` minutes): the **outward** time runs from
    leaving the origin node (walking to a stop) to ``τ``, on the latest trip that, with the walk
    from the alighting stop, arrives by ``τ``; the **return** runs from the end of the visit
    (``τ`` + visit length) to arriving back at the origin node, on the first trip that can be
    reached after the visit. One trip per direction, no change of bus. The walking legs are the
    stop links only: a person boards and alights at the stops linked to the origin's node and to
    the facility's node (how far someone walks to another stop is left to the model, #94). No
    outward or no return trip: weight 0.
    """
    link = {sid: (node, minutes) for sid, _, node, minutes, _ in TRANSIT_STOPS}
    inf = float("inf")
    trips = trip_rows()
    visit = {row[0]: int(row[2]) for row in SERVICE_CONFIG}
    mode_col, ml_col = PARAMETER_COLUMNS.index("mode"), PARAMETER_COLUMNS.index("most_likely")
    t0 = next(
        float(r[ml_col])
        for r in PARAMETER_VALUES
        if r[0] == "t0" and r[mode_col] == "public_transport"
    )
    days = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
    rows: list[tuple[str, ...]] = []
    for uid, fid, sid in TRANSIT_CASES:
        home = f"N-{uid}"
        fnode = next(node for f, *_, node, _ in FACILITIES if f == fid)
        at_home = {s: m if n == home else inf for s, (n, m) in link.items()}  # stop ↔ home
        at_fac = {s: m if n == fnode else inf for s, (n, m) in link.items()}  # stop ↔ facility
        weights = []
        for d, day in enumerate(days):
            rides = [
                (a, dep, b, arr)
                for _, _, calendar, _, _, calls in trips
                if TRANSIT_CALENDAR[calendar][d]
                for k, (a, dep) in enumerate(calls)
                for b, arr in calls[k + 1 :]
            ]
            for open_min, close_min in _service_hours(fid, sid).get(day, []):
                for tau in range(open_min, close_min - visit[sid] + 1, TRANSIT_STEP_MIN):
                    end = tau + visit[sid]
                    leave = max(
                        (dep - at_home[a] for a, dep, b, arr in rides if arr + at_fac[b] <= tau),
                        default=None,
                    )
                    back = min(
                        (arr + at_home[b] for a, dep, b, arr in rides if dep >= end + at_fac[a]),
                        default=None,
                    )
                    out = None if leave is None or leave == -inf else tau - leave
                    ret = None if back is None or back == inf else back - end
                    total = None if out is None or ret is None else out + ret
                    w = 0.0 if total is None else gaussian_weight(total, t0)
                    weights.append(w)
                    rows.append(
                        (
                            uid,
                            fid,
                            sid,
                            day,
                            hhmm(tau),
                            *("" if v is None else _fmt(v) for v in (out, ret, total)),
                            f"{w:.6f}",
                        )
                    )
        mean = sum(weights) / len(weights)
        rows.append((uid, fid, sid, "week", "mean", "", "", "", f"{mean:.6f}"))
    return rows


def edge_times(eid: str, mode: str, length: float) -> tuple[float | None, float | None]:
    """Return the minutes of edge ``eid`` by ``mode``: (from → to, to → from)."""
    same = length / KM * MIN_PER_KM[mode]
    return DIRECTED.get((eid, mode), (same, same))


def edge_slope(eid: str) -> float:
    """Slope of edge ``eid`` in % from → to, from the elevation of its ends (R13; OQ-36).

    Rounded to three decimals, as the hub writes it in a package (``slope_pct``, DP-003).
    """
    a, b, length = next((a, b, length) for e, a, b, length, _ in EDGES if e == eid)
    return round(100 * (ELEVATION_M[b] - ELEVATION_M[a]) / length, 3)


def slope_factor(slope_pct: float) -> float:
    """``k(S) = exp(3.5·(|S + 0.05| − 0.05))`` (Tobler 1993; OQ-36), ``S`` in the way walked."""
    return math.exp(3.5 * (abs(slope_pct / 100 + 0.05) - 0.05))


def travelled_times(eid: str, mode: str, length: float) -> tuple[float | None, float | None]:
    """Minutes of an edge as people travel it: on foot with the slope of each direction."""
    there, back = edge_times(eid, mode, length)
    if mode == "walk":
        slope = edge_slope(eid)
        there = None if there is None else there * slope_factor(slope)
        back = None if back is None else back * slope_factor(-slope)
    return there, back


def zone_of_point(x_km: float, y_km: float) -> str:
    """Zone type of a point (km) strictly inside a zone (#208); a point on a boundary is refused."""
    for _, _, zone_type, (x0, y0, x1, y1) in ZONES:
        if x0 < x_km < x1 and y0 < y_km < y1:
            return zone_type
    raise ValueError(f"point ({x_km}, {y_km}) is on a zone boundary or outside every zone")


def _zone_of_box(x0: float, y0: float, x1: float, y1: float) -> str | None:
    for _, _, zone_type, (a0, b0, a1, b1) in ZONES:
        if a0 <= x0 and x1 <= a1 and b0 <= y0 and y1 <= b1:
            return zone_type
    return None


def node_km() -> dict[str, tuple[float, float]]:
    """Position of every network node in km of the fictional grid."""
    out = {f"N-{uid}": ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for uid, _, _, b in UNITS}
    out |= {node: xy for *_, node, xy in FACILITIES}
    for _, _, _, node, x, y, *_ in SETTLEMENTS:
        out.setdefault(node, (x, y))
    out |= {node: (x, y) for node, x, y in ZONE_BOUNDARY_NODES}
    return out


# Edges whose drawn line differs from the straight one between their nodes (km): the road E10
# winds east of the steps E14 (#63). It stays inside its zone.
EDGE_BENDS = {"E10": ((5.15, 2.55), (5.25, 2.65), (5.3, 2.75), (5.25, 2.85), (5.15, 2.95))}


def edge_zone(eid: str) -> str:
    """Zone type of an edge (#208): its whole line lies in one zone (OQ-53 splits the others)."""
    edge = next(e for e in EDGES if e[0] == eid)
    xy = node_km()
    points = [xy[edge[1]], *EDGE_BENDS.get(eid, ()), xy[edge[2]]]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    zone = _zone_of_box(min(xs), min(ys), max(xs), max(ys))
    if zone is None:
        raise ValueError(f"edge {eid} crosses a zone boundary: split it there")
    return zone


def unit_zone(uid: str) -> str:
    """Zone type of a unit's centroid, its starting point for staff trips (#208)."""
    return zone_of_point(*node_km()[f"N-{uid}"])


def facility_zone(fid: str) -> str:
    """Zone type of a facility (#208)."""
    return zone_of_point(*next(xy for f, *_, xy in FACILITIES if f == fid))


# Hand-check cases of car times with traffic and parking (OQ-53; #208): (unit, facility,
# service, direction). A2 -> F1 stays in town; A5 -> F1 is the route through two zones (the
# village slope, then the town); A3 -> F4 crosses into the countryside of M-B; F3 -> A4 is a
# home-care trip of the staff from the town up to the village A4, parked at the unit.
CAR_ZONE_CASES = [
    ("A2", "F1", "S-SD", "to_facility"),
    ("A5", "F1", "S-SD", "to_facility"),
    ("A3", "F4", "S-SD", "to_facility"),
    ("F3", "A4", "S-HC", "from_facility"),
]


def _most_likely(parameter: str) -> dict[str, float]:
    zone_col, ml_col = PARAMETER_COLUMNS.index("zone_type"), PARAMETER_COLUMNS.index("most_likely")
    return {r[zone_col]: float(r[ml_col]) for r in PARAMETER_VALUES if r[0] == parameter}


def car_zone_times() -> list[tuple[str, ...]]:
    """Hand-check car times with traffic and parking, at the most likely values (OQ-53; #208).

    Each car edge's minutes are multiplied by the traffic factor of its zone type, the shortest
    path is found on those minutes, and the parking minutes of the destination's zone type are
    added once: the facility for a client trip, the unit for a staff trip (``from_facility``).
    """
    factor, parking = _most_likely("traffic_factor"), _most_likely("parking_min")
    adjacency: dict[str, list[tuple[str, float, float, str]]] = {}
    for eid, a, b, length, _ in EDGES:
        there, back = edge_times(eid, "car", length)
        k = factor[edge_zone(eid)]
        if there is not None:
            adjacency.setdefault(a, []).append((b, there * k, there, eid))
        if back is not None:
            adjacency.setdefault(b, []).append((a, back * k, back, eid))
    rows: list[tuple[str, ...]] = []
    for first, second, sid, direction in CAR_ZONE_CASES:
        if direction == "to_facility":
            uid, fid = first, second
            start = f"N-{uid}"
            end = next(node for f, *_, node, _ in FACILITIES if f == fid)
            destination_zone = facility_zone(fid)
        else:
            fid, uid = first, second
            start = next(node for f, *_, node, _ in FACILITIES if f == fid)
            end = f"N-{uid}"
            destination_zone = unit_zone(uid)
        best: dict[str, tuple[float, float, list[str], list[str]]] = {}
        heap: list[tuple[float, float, str, list[str], list[str]]] = [
            (0.0, 0.0, start, [start], [])
        ]
        while heap:
            timed, plain, node, path, edges = heapq.heappop(heap)
            if node in best:
                continue
            best[node] = (timed, plain, path, edges)
            for nxt, w, w0, eid in adjacency.get(node, []):
                if nxt not in best:
                    heapq.heappush(heap, (timed + w, plain + w0, nxt, [*path, nxt], [*edges, eid]))
        timed, plain, path, edges = best[end]
        park = parking[destination_zone]
        rows.append(
            (
                uid,
                fid,
                sid,
                direction,
                _fmt(round(plain, 6)),
                _fmt(round(timed, 6)),
                destination_zone,
                _fmt(park),
                _fmt(round(timed + park, 6)),
                " > ".join(path),
                " > ".join(f"{e}:{edge_zone(e)}" for e in edges),
            )
        )
    return rows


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
                ("zone_type", "TEXT"),
                *lifecycle,
            ],
            (
                (
                    _square(box),
                    (
                        uid,
                        f"Unit {uid} (fictional)",
                        mid,
                        role,
                        unit_zone(uid),
                        "synthetic",
                        VALID_FROM,
                        None,
                    ),
                )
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
                ("zone_type", "TEXT"),
                *lifecycle,
            ],
            (
                (
                    _point(*xy),
                    (
                        fid,
                        name,
                        ftype,
                        mid,
                        role,
                        node,
                        facility_zone(fid),
                        "synthetic",
                        VALID_FROM,
                        None,
                    ),
                )
                for fid, name, ftype, mid, role, node, xy in FACILITIES
            ),
        ),
        (
            "residential_areas",
            "POLYGON",
            SRID,
            "Residential parts of the spatial units, one per settlement (OQ-51; #193, #210)",
            [("area_id", "TEXT NOT NULL UNIQUE"), ("unit_id", "TEXT"), ("name", "TEXT")],
            ((_square(box), (oid, uid, name)) for oid, uid, name, _, _, _, _, box in SETTLEMENTS),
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
                ("zone_type", "TEXT"),
            ],
            (
                (_point(x, y), (oid, uid, name, node, share, zone_of_point(x, y)))
                for oid, uid, name, node, x, y, share, _ in SETTLEMENTS
            ),
        ),
        (
            "zones",
            "POLYGON",
            SRID,
            "Zone types for traffic and parking: urban, peri_urban, rural (OQ-53, OQ-54; #208)",
            [
                ("zone_id", "TEXT NOT NULL UNIQUE"),
                ("municipality_id", "TEXT"),
                ("zone_type", "TEXT"),
            ],
            ((_square(box), (zid, mid, zone_type)) for zid, mid, zone_type, box in ZONES),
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
    for node, x, y in ZONE_BOUNDARY_NODES:
        out.append((node, *_xy(x, y), "zone_boundary"))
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


def _adjacency(mode: str, closed: frozenset[str]) -> dict[str, list[tuple[str, float]]]:
    adjacency: dict[str, list[tuple[str, float]]] = {}
    for eid, a, b, length, _ in EDGES:
        if eid in closed:
            continue
        there, back = travelled_times(eid, mode, length)
        if there is not None:
            adjacency.setdefault(a, []).append((b, there))
        if back is not None:
            adjacency.setdefault(b, []).append((a, back))
    return adjacency


def shortest_times(
    mode: str, closed: frozenset[str], direction: str = "to_facility"
) -> dict[str, dict[str, tuple[float, list[str]]]]:
    """Dijkstra on the directed network (ADR 0024), on foot with the slope (OQ-36).

    ``to_facility``: from every unit centroid, ``{unit node: {node: (minutes, path)}}``.
    ``from_facility``: from every facility node, ``{facility node: {node: (minutes, path)}}``.
    """
    adjacency = _adjacency(mode, closed)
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
            "zone_type",
            "slope_pct",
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
                edge_zone(eid),
                _fmt(edge_slope(eid)),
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
                            (
                                scenario_id,
                                mode,
                                direction,
                                uid,
                                fid,
                                f"{round(minutes, 6):.10g}",
                                " > ".join(path),
                            )
                        )
    _write_csv(
        out / "hand_check_travel_times.csv",
        ["scenario_id", "mode", "direction", "unit_id", "facility_id", "travel_time_min", "path"],
        rows,
    )
    _write_csv(
        out / "hand_check_car_zones.csv",
        [
            "unit_id",
            "facility_id",
            "service_id",
            "direction",
            "network_min",
            "with_traffic_min",
            "parking_zone_type",
            "parking_min",
            "car_time_min",
            "path",
            "edge_zones",
        ],
        car_zone_times(),
    )
    write_gtfs(out / "gtfs")
    _write_csv(
        out / "transit_stop_links.csv",
        ["stop_id", "node_id", "walk_min"],
        ((sid, node, minutes) for sid, _, node, minutes, _ in TRANSIT_STOPS),
    )
    _write_csv(
        out / "hand_check_transit.csv",
        [
            "unit_id",
            "facility_id",
            "service_id",
            "day",
            "examined_time",
            "outward_min",
            "return_min",
            "round_trip_min",
            "weight",
        ],
        transit_round_trips(),
    )
    (out / "scenarios").mkdir(exist_ok=True)
    (out / "scenarios" / f"{SCENARIO['id']}.json").write_text(
        json.dumps(SCENARIO, indent=2) + "\n", encoding="utf-8"
    )


GTFS_HEADERS = {
    "agency.txt": ["agency_id", "agency_name", "agency_url", "agency_timezone"],
    "stops.txt": ["stop_id", "stop_name", "stop_lat", "stop_lon"],
    "routes.txt": ["route_id", "agency_id", "route_short_name", "route_long_name", "route_type"],
    "trips.txt": ["route_id", "service_id", "trip_id", "trip_headsign", "direction_id"],
    "stop_times.txt": ["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"],
    "calendar.txt": [
        "service_id",
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
        "start_date",
        "end_date",
    ],
}
"""The GTFS subset of the demo (#64): the required columns of each file, nothing else."""


def gtfs_rows() -> dict[str, list[tuple[object, ...]]]:
    """Rows of each GTFS file (``routes.txt``, …; GTFS Schedule reference, required columns)."""
    xy = stop_xy()
    stops = []
    for sid, name, *_ in TRANSIT_STOPS:
        lon, lat = lon_lat(*xy[sid])
        stops.append((sid, name, f"{lat:.6f}", f"{lon:.6f}"))
    trips = trip_rows()
    return {
        "agency.txt": [GTFS_AGENCY],
        "stops.txt": stops,
        "routes.txt": [(r, GTFS_AGENCY[0], short, long, 3) for r, short, long in TRANSIT_ROUTES],
        "trips.txt": [(route, cal, trip, head, d) for trip, route, cal, d, head, _ in trips],
        "stop_times.txt": [
            (trip, f"{hhmm(m)}:00", f"{hhmm(m)}:00", stop, k)
            for trip, *_, calls in trips
            for k, (stop, m) in enumerate(calls, start=1)
        ],
        "calendar.txt": [(c, *days, *CALENDAR_DATES) for c, days in TRANSIT_CALENDAR.items()],
    }


def write_gtfs(out: Path) -> None:
    """Write the GTFS subset (CSV files with the ``.txt`` names of GTFS)."""
    out.mkdir(exist_ok=True)
    for name, rows in gtfs_rows().items():
        _write_csv(out / name, GTFS_HEADERS[name], rows)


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
            "buffer_rule": "travel time within 45 minutes (OQ-28); the whole of M-B in the demo",
        },
        "coverage": {
            m: {
                layer: "synthetic"
                for layer in ("boundaries", "population", "facilities", "network")
            }
            for m in ("M-A", "M-B")
        },
        "processing_notes": ["DP-001"],
        "provenance": "Generated by scripts/generate_demo_data.py (standard library, no randomness).",
        "licence": "AGPL-3.0-or-later (synthetic data, part of the repository)",
        "changelog": [
            {"version": PACKAGE_VERSION, "date": GENERATED, "changes": "Initial demo dataset."}
        ],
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
