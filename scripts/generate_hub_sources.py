#!/usr/bin/env python3
"""Generate the synthetic "national" raw sources and demo facility files for the hub (DP-005).

Writes ``data/synthetic/demo/hub/``:

* ``sources/``: raw sources as a national provider would deliver them, covering **six**
  fictional municipalities, so onboarding only some of them can be tested:

  - ``boundaries.gpkg`` (table ``municipalities``: ``municipality_code``, ``name``);
  - ``spatial_units.gpkg`` (table ``spatial_units``: ``unit_code``, ``name``,
    ``municipality_code``, ``total_population``: all residents). The unit is data, not an
    assumption: here square "communities";
  - ``network.gpkg`` (tables ``nodes``: ``node_code``; ``edges``: ``edge_code``, ``from_node``,
    ``to_node``, ``length_m``, ``travel_time_walk_min``, ``travel_time_car_min``, ``closable``);
  - ``population.csv`` (``unit_code``, ``settlement_code``, ``block_code``, ``group_id``,
    ``population``): per unit, or per settlement or building block near the boundary of E and F;
  - ``settlements.gpkg`` (tables ``settlements``: ``settlement_code``, ``name``;
    ``building_blocks``: ``block_code``, ``settlement_code``) of the postal codes of E and F;
  - ``groups.csv`` and ``services.csv`` (the catalogue of groups and services);
  - ``gtfs.zip``: a regional public transport feed (GTFS): the two lines of the demo (DP-001)
    and a regional line 3 from A3 through B to D1 in M-D, with a stop in an industrial area of
    B1 on a road the network lacks, plus exceptions by date (#195);
  - ``sources.json``: the metadata used to register each file (``make uat-hub``).

* ``origins/``: two versions of the optional origins source (table ``origins``: ``origin_id``,
  ``unit_id``, ``name``, ``node_id``, ``population_share``; R13a, OQ-51, #194), registered by hand
  (UAT 02): ``origins.gpkg`` for every spatial unit, and ``origins-incomplete.gpkg`` without B2.
  They are not in ``sources.json``, since a package without origins is the usual case;

* ``imports/``: facility files for the import screen: a valid file for each of M-A, M-B and M-E, a
  file with deliberate errors, a file with personal-data columns, and an update of M-A.

Municipalities A and B and their units, groups, services, population, facilities and network
are those of the demo dataset (``generate_demo_data.py``), so hub packages use the same ids.
C lies north of A (it touches A4 and A5 only) and D east of B. E and F lie 160 km east of A,
beyond the candidate area of the others, and hold the postal codes that a municipal boundary
crosses (OQ-58, #274). Everything is invented and lies in open sea; **no value is a research
parameter**.

Standard library only, deterministic::

    python3 scripts/generate_hub_sources.py [--out DIR]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import zipfile
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import generate_demo_data as demo  # noqa: E402  (sibling script, constants only)
from solidaritynode_backend.gpkg import write_geopackage  # noqa: E402  (standard library only)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "synthetic" / "demo" / "hub"
GENERATED = "2026-11-26"
SOURCE_VERSION = "2026-12"
UNCHANGED_VERSION = "2026-11"  # groups, services and timetable: the same files since then
NOTE = "DP-005"

MUNICIPALITIES = [
    # code, name, (x0, y0, x1, y1) in km
    ("M-A", "Municipality A (fictional)", (0, 0, 6, 4)),
    ("M-B", "Municipality B (fictional)", (6, 0, 8, 4)),
    ("M-C", "Municipality C (fictional)", (0, 4, 3, 6)),
    ("M-D", "Municipality D (fictional)", (8, 0, 10, 4)),
    ("M-E", "Municipality E (fictional)", (160, 0, 164, 8)),
    ("M-F", "Municipality F (fictional)", (164, 0, 168, 8)),
]
# Postal codes around the boundary of M-E and M-F (x = 164 km; OQ-58, #274). The source gives a
# postal code one municipality, that of its post office. No Greek postal code starts with 9.
POSTAL_CODES = [
    ("90001", "M-E", (160, 6, 165.5, 8)),  # crossed over fields only: stays whole
    ("90002", "M-E", (160, 4, 168, 6)),  # a village on each side
    ("90003", "M-E", (160, 2, 168, 4)),  # one settlement cut, with building blocks
    ("90004", "M-F", (165.5, 6, 168, 8)),  # not crossed
    ("90005", "M-E", (160, 0, 168, 2)),  # one settlement cut, without building blocks
]
SETTLEMENT_AREAS = [
    # code, name, residential area (x0, y0, x1, y1) in km
    ("OIK-1", "Village 1 (fictional)", (161.8, 6.9, 162.2, 7.1)),
    ("OIK-2", "Village 2 (fictional)", (161.8, 4.9, 162.2, 5.1)),
    ("OIK-3", "Village 3 (fictional)", (165.85, 4.9, 166.15, 5.1)),
    ("OIK-4", "Settlement 4 (fictional)", (163.6, 2.9, 164.2, 3.1)),  # cut: 400 m | 200 m
    ("OIK-5", "Village 5 (fictional)", (166.55, 6.9, 166.95, 7.1)),
    ("OIK-6", "Settlement 6 (fictional)", (163.7, 0.9, 164.2, 1.1)),  # cut: 300 m | 200 m
]
# Building blocks of OIK-4, 180 x 80 m, with streets of 20 m between them; the boundary runs along
# a street, so each block lies in one municipality: OT-1, 2, 4, 5 in M-E and OT-3, 6 in M-F.
BLOCKS = [
    (f"OT-{n}", "OIK-4", (x, y, x + 0.18, y + 0.08))
    for n, (x, y) in enumerate(
        ((x, y) for y in (2.91, 3.01) for x in (163.61, 163.81, 164.01)), start=1
    )
]
# Residents per (postal code, settlement, building block) and group; invented.
PLACE_POPULATION = {
    ("90001", "OIK-1", ""): (240, 60, 150),
    ("90002", "OIK-2", ""): (130, 35, 80),
    ("90002", "OIK-3", ""): (90, 25, 60),
    ("90003", "OIK-4", "OT-1"): (10, 3, 6),
    ("90003", "OIK-4", "OT-2"): (12, 4, 7),
    ("90003", "OIK-4", "OT-3"): (28, 8, 17),
    ("90003", "OIK-4", "OT-4"): (9, 2, 5),
    ("90003", "OIK-4", "OT-5"): (11, 3, 6),
    ("90003", "OIK-4", "OT-6"): (30, 9, 19),
    ("90004", "OIK-5", ""): (70, 18, 45),
    ("90005", "OIK-6", ""): (101, 28, 55),
}
# One network node per village, one on each side of a cut settlement: (x, y) in km, elevation (m).
POSTAL_NODES = {
    "N-OIK-1": ((162, 7), 240),
    "N-OIK-2": ((162, 5), 180),
    "N-OIK-3": ((166, 5), 150),
    "N-OIK-4E": ((163.8, 3), 120),
    "N-OIK-4F": ((164.1, 3), 118),
    "N-OIK-5": ((166.75, 7), 210),
    "N-OIK-6E": ((163.85, 1), 90),
    "N-OIK-6F": ((164.1, 1), 88),
}
# Origins of the postal codes: each village on its node. A split postal code has origins for each
# part, by the id the hub gives the part (DP-003 step 3a). (origin id, spatial unit, node)
POSTAL_ORIGINS = [
    ("90001-1", "90001", "N-OIK-1"),
    ("90002-M-E-1", "90002-M-E", "N-OIK-2"),
    ("90002-M-F-1", "90002-M-F", "N-OIK-3"),
    ("90003-M-E-1", "90003-M-E", "N-OIK-4E"),
    ("90003-M-F-1", "90003-M-F", "N-OIK-4F"),
    ("90004-1", "90004", "N-OIK-5"),
    ("90005-M-E-1", "90005-M-E", "N-OIK-6E"),
    ("90005-M-F-1", "90005-M-F", "N-OIK-6F"),
]
WITHOUT_ORIGIN = "B2"  # the unit that origins-incomplete.gpkg leaves out
UNITS = [
    *((uid, mun, box) for uid, mun, _, box in demo.UNITS),
    ("C1", "M-C", (0, 4, 1.5, 6)),
    ("C2", "M-C", (1.5, 4, 3, 6)),
    ("D1", "M-D", (8, 0, 10, 2)),
    ("D2", "M-D", (8, 2, 10, 4)),
]
POPULATION = {
    **demo.POPULATION,
    "C1": (150, 40, 90),
    "C2": (120, 30, 70),
    "D1": (200, 55, 140),
    "D2": (180, 50, 110),
}
# All residents per unit (OQ-6), each at least every group of its unit; invented beyond the demo.
TOTAL_POPULATION = {
    **demo.TOTAL_POPULATION,
    "C1": 690,
    "C2": 540,
    "D1": 920,
    "D2": 830,
    "90001": 1110,
    "90002": 1015,
    "90003": 460,
    "90004": 320,
    "90005": 465,
}


def _whole_edges() -> list[tuple[str, str, str, float, bool]]:
    """The demo's edges, with the two parts of an edge split at a zone boundary joined again.

    The national source has no zones (#208), so it gives E03, E06, E08 and E09 whole.
    """
    split_nodes = {node for node, _, _ in demo.ZONE_BOUNDARY_NODES}
    out: list[tuple[str, str, str, float, bool]] = []
    for eid, a, b, length, closable in demo.EDGES:
        if a in split_nodes:  # the second part, listed right after the first
            first = out.pop()
            out.append((eid[:-1], first[1], b, first[3] + length, closable))
        else:
            out.append((eid, a, b, length, closable))
    return out


EDGES = [
    *_whole_edges(),
    # Hub-only edges from E21, so they never collide with the demo's own edge codes.
    ("E21", "N-A4", "N-C1", 2000, False),  # crosses the boundary A/C
    ("E22", "N-C1", "N-C2", 1500, False),
    ("E23", "N-B1", "N-D1", 2000, False),  # crosses the boundary B/D
    ("E24", "N-D1", "N-D2", 2000, False),
    ("E25", "N-B2", "N-D2", 2000, False),
    ("E26", "N-OIK-1", "N-OIK-2", 2200, False),
    ("E27", "N-OIK-2", "N-OIK-3", 4200, False),  # crosses the boundary E/F
    ("E28", "N-OIK-2", "N-OIK-4E", 2900, False),
    ("E29", "N-OIK-4E", "N-OIK-4F", 300, False),  # crosses the boundary E/F
    ("E30", "N-OIK-4F", "N-OIK-3", 2900, False),
    ("E31", "N-OIK-3", "N-OIK-5", 2300, False),
    ("E32", "N-OIK-4E", "N-OIK-6E", 2100, False),
    ("E33", "N-OIK-6E", "N-OIK-6F", 250, False),  # crosses the boundary E/F
]
# Elevation of the hub-only nodes (placeholders): M-C beyond the hill of A4, M-D east of B.
ELEVATION_M = {**demo.ELEVATION_M, "N-C1": 210, "N-C2": 180, "N-D1": 85, "N-D2": 130}
ELEVATION_M |= {node: elevation for node, (_, elevation) in POSTAL_NODES.items()}
FACILITY_NODES = {node: (x, y) for _, _, _, _, _, node, (x, y) in demo.FACILITIES}

# Facility files (import template columns, docs/data-processing/facility-import.md).
FACILITY_COLUMNS = [
    "facility_id",
    "external_id",
    "name",
    "municipality",
    "x",
    "y",
    "lon",
    "lat",
    "address",
    "facility_type",
    "service_id",
    "places",
    "staff",
    "throughput",
    "throughput_unit",
    *demo.FACILITY_CAPACITY_COLUMNS,
    "operating_hours",
    "status",
    "quality",
    "public_phone",
    "public_email",
    "source",
    "notes",
]
SERVICE_UNIT = {sid: unit for sid, _, unit, _ in demo.SERVICES}
HOURS = "Mon-Fri 08:00-16:00"
# Hours of one service that differ from the facility's (HOURS); empty elsewhere.
SERVICE_HOURS = {("F4", "S-SD"): "Mo-Fr 08:00-14:00"}
# OQ-42 fields of a facility that DP-001 does not have: an expert's estimate (placeholder).
ESTIMATED_CAPACITY = (35, "", None, "expert", "expert", "expert", "")


def _xy(x_km: float, y_km: float) -> tuple[float, float]:
    return demo._xy(x_km, y_km)


def _ring(box: Sequence[float]) -> list[list[float]]:
    x0, y0, x1, y1 = box
    return [list(_xy(*p)) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))]


def _nodes() -> dict[str, tuple[float, float]]:
    out = {f"N-{uid}": ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for uid, _, b in UNITS}
    out.update(FACILITY_NODES)
    for _, _, _, node, x, y, *_ in demo.SETTLEMENTS:  # the hamlet of A5 (#193)
        out.setdefault(node, (x, y))
    out |= {node: xy for node, (xy, _) in POSTAL_NODES.items()}
    return out


# Regional line 3 (#195; placeholders): A3 – community centre F4 – industrial area of B1 – D1,
# on weekdays. The industrial area lies 700 m from the nearest walking edge, on a road the
# network source lacks, so the hub reports it and leaves it out; D1 lies in M-D, outside study
# area A, so it is left out too. Exceptions by date: no weekday service on 25 December, and a
# Christmas Eve bus on line 1 that runs on that date only (not in a typical week).
LINE3_STOPS = [
    # stop id, name, (x, y) km
    ("ST-F4", "Community centre 4 (fictional)", (6.5, 1 - 1 / 12)),
    ("ST-IND", "Industrial area B1 (fictional)", (7.0, 0.3)),
    ("ST-D1", "D1 (fictional)", (9.0, 1 - 1 / 12)),
]
LINE3_PATTERNS = {
    0: ("D1", [("ST-A3", 0), ("ST-F4", 4), ("ST-IND", 7), ("ST-D1", 13)]),
    1: ("A3", [("ST-D1", 0), ("ST-IND", 6), ("ST-F4", 9), ("ST-A3", 13)]),
}
LINE3_TRIPS = [(0, "07:45"), (0, "16:30"), (1, "07:00"), (1, "15:45")]
CALENDAR_DATES = [("WD", "20261225", "2"), ("XMAS", "20261224", "1")]
XMAS_TRIP = ("L1-XMAS-0-2000", "20:00")


def gtfs_feed() -> dict[str, list[tuple[object, ...]]]:
    """Rows of every file of the regional feed (the demo's GTFS subset plus line 3)."""
    rows = {name: list(r) for name, r in demo.gtfs_rows().items()}
    for sid, name, (x, y) in LINE3_STOPS:
        lon, lat = demo.lon_lat(*_xy(x, y))
        rows["stops.txt"].append((sid, name, f"{lat:.6f}", f"{lon:.6f}"))
    rows["routes.txt"].append(
        ("L3", demo.GTFS_AGENCY[0], "3", "A3 – Community centre 4 – D1 (fictional)", 3)
    )

    def minute(t: str) -> int:
        return int(t[:2]) * 60 + int(t[3:])

    def hhmm(m: int) -> str:
        return f"{m // 60:02d}:{m % 60:02d}:00"

    trips = [(f"L3-WD-{d}-{t.replace(':', '')}", "L3", "WD", d, t) for d, t in LINE3_TRIPS] + [
        (XMAS_TRIP[0], "L1", "XMAS", 0, XMAS_TRIP[1])
    ]
    for trip, route, cal, direction, first in trips:
        head, pattern = LINE3_PATTERNS[direction] if route == "L3" else demo._PATTERNS[("L1", 0)]
        rows["trips.txt"].append((route, cal, trip, head, direction))
        for k, (stop, offset) in enumerate(pattern, start=1):
            at = hhmm(minute(first) + offset)
            rows["stop_times.txt"].append((trip, at, at, stop, k))
    rows["calendar_dates.txt"] = list(CALENDAR_DATES)
    return rows


def _gtfs_zip(path: Path) -> None:
    """Write the feed as a zip with fixed dates and no compression (byte-for-byte stable)."""
    headers = {**demo.GTFS_HEADERS, "calendar_dates.txt": ["service_id", "date", "exception_type"]}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        for name, rows in gtfs_feed().items():
            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerow(headers[name])
            writer.writerows(rows)
            info = zipfile.ZipInfo(name, date_time=(2026, 11, 26, 0, 0, 0))
            info.external_attr = 0o644 << 16
            archive.writestr(info, buffer.getvalue().encode("utf-8"))


def write_sources(out: Path) -> None:
    """Write the raw source files and ``sources.json``."""
    out.mkdir(parents=True, exist_ok=True)
    srs = [demo.GREEK_GRID]
    stamp = f"{GENERATED}T00:00:00.000Z"
    mun_rows = [
        ({"type": "Polygon", "coordinates": [_ring(box)]}, [code, name])
        for code, name, box in MUNICIPALITIES
    ]
    write_geopackage(
        out / "boundaries.gpkg",
        srs,
        [
            (
                "municipalities",
                "POLYGON",
                demo.SRID,
                "Synthetic municipal boundaries (national source)",
                (("municipality_code", "TEXT"), ("name", "TEXT")),
                mun_rows,
            )
        ],
        stamp,
        reproducible=True,
    )
    unit_rows = [
        (
            {"type": "Polygon", "coordinates": [_ring(box)]},
            [uid, f"Unit {uid} (fictional)", mun, TOTAL_POPULATION[uid]],
        )
        for uid, mun, box in UNITS
    ]
    unit_rows += [
        (
            {"type": "Polygon", "coordinates": [_ring(box)]},
            [code, f"Postal code {code} (fictional)", mun, TOTAL_POPULATION[code]],
        )
        for code, mun, box in POSTAL_CODES
    ]
    write_geopackage(
        out / "spatial_units.gpkg",
        srs,
        [
            (
                "spatial_units",
                "POLYGON",
                demo.SRID,
                "Synthetic spatial units (national source)",
                (
                    ("unit_code", "TEXT"),
                    ("name", "TEXT"),
                    ("municipality_code", "TEXT"),
                    ("total_population", "INTEGER"),
                ),
                unit_rows,
            )
        ],
        stamp,
        reproducible=True,
    )
    nodes = _nodes()
    node_rows = [
        ({"type": "Point", "coordinates": list(_xy(x, y))}, [nid, float(ELEVATION_M[nid])])
        for nid, (x, y) in sorted(nodes.items())
    ]
    edge_rows = []
    for eid, a, b, length, closable in EDGES:
        line = [list(_xy(*nodes[a])), list(_xy(*nodes[b]))]
        # Direction (ADR 0024) in the two forms a source may use (DP-003): walking as a time per
        # direction, cars as an OSM-style one-way field ("-1": only against the drawing order).
        walk, walk_back = demo.edge_times(eid, "walk", length)
        car, car_back = demo.edge_times(eid, "car", length)
        # "-1": cars only against the drawing order; "no" also where cars cannot pass at all
        # (no car time either way, a flight of steps).
        if car is None and car_back is None:
            oneway_car = "no"
        else:
            oneway_car = "-1" if car is None else ("yes" if car_back is None else "no")
        edge_rows.append(
            (
                {"type": "LineString", "coordinates": line},
                [
                    eid,
                    a,
                    b,
                    float(length),
                    walk,
                    car if car is not None else car_back,
                    walk_back,
                    oneway_car,
                    1 if closable else 0,
                    # Steps as OpenStreetMap tags them (DP-003; #91): highway=steps.
                    "steps" if (eid, "walk") in demo.STEPS else "residential",
                ],
            )
        )
    write_geopackage(
        out / "network.gpkg",
        srs,
        [
            (
                "nodes",
                "POINT",
                demo.SRID,
                "Synthetic network nodes",
                (("node_code", "TEXT"), ("elevation_m", "REAL")),
                node_rows,
            ),
            (
                "edges",
                "LINESTRING",
                demo.SRID,
                "Synthetic network edges",
                (
                    ("edge_code", "TEXT"),
                    ("from_node", "TEXT"),
                    ("to_node", "TEXT"),
                    ("length_m", "REAL"),
                    ("travel_time_walk_min", "REAL"),
                    ("travel_time_car_min", "REAL"),
                    ("travel_time_walk_tf_min", "REAL"),
                    ("oneway_car", "TEXT"),
                    ("closable", "BOOLEAN"),
                    ("highway", "TEXT"),
                ),
                edge_rows,
            ),
        ],
        stamp,
        reproducible=True,
    )
    _write_csv(
        out / "population.csv",
        ["unit_code", "settlement_code", "block_code", "group_id", "population"],
        [
            (*place, gid, counts[k])
            for place, counts in [
                *(((uid, "", ""), POPULATION[uid]) for uid, _, _ in UNITS),
                *PLACE_POPULATION.items(),
            ]
            for k, (gid, *_) in enumerate(demo.GROUPS)
        ],
    )
    write_geopackage(
        out / "settlements.gpkg",
        srs,
        [
            (
                table,
                "POLYGON",
                demo.SRID,
                description,
                ((code_column, "TEXT"), (other_column, "TEXT")),
                [
                    ({"type": "Polygon", "coordinates": [_ring(box)]}, [code, other])
                    for code, other, box in rows
                ],
            )
            for table, description, code_column, other_column, rows in (
                (
                    "settlements",
                    "Synthetic settlements (residential areas)",
                    "settlement_code",
                    "name",
                    SETTLEMENT_AREAS,
                ),
                (
                    "building_blocks",
                    "Synthetic building blocks",
                    "block_code",
                    "settlement_code",
                    BLOCKS,
                ),
            )
        ],
        stamp,
        reproducible=True,
    )
    _write_csv(out / "groups.csv", ["group_id", "name", "definition_rule"], demo.GROUPS)
    _write_csv(
        out / "services.csv",
        ["service_id", "name", "service_unit", "max_acceptable_wait"],
        demo.SERVICES,
    )
    _gtfs_zip(out / "gtfs.zip")
    common = {
        "coverage": "national",
        "version": SOURCE_VERSION,
        "licence": "AGPL-3.0-or-later",
        "attribution": "Synthetic data generated by scripts/generate_hub_sources.py",
        "processing_note": NOTE,
        "quality": "open_data",
        "synthetic": True,
    }
    metadata = [
        {
            "file": "boundaries.gpkg",
            "name": "Synthetic national boundaries",
            "layer_type": "boundaries",
            **common,
        },
        {
            "file": "spatial_units.gpkg",
            "name": "Synthetic national spatial units",
            "layer_type": "spatial_units",
            **common,
        },
        {
            "file": "network.gpkg",
            "name": "Synthetic national road network",
            "layer_type": "network",
            **common,
        },
        {
            "file": "population.csv",
            "name": "Synthetic national population",
            "layer_type": "population",
            **common,
        },
        {
            "file": "settlements.gpkg",
            "name": "Synthetic national settlements",
            "layer_type": "settlements",
            **common,
        },
        {"file": "groups.csv", "name": "Synthetic social groups", "layer_type": "groups", **common},
        {"file": "services.csv", "name": "Synthetic services", "layer_type": "services", **common},
        {
            "file": "gtfs.zip",
            "name": "Synthetic regional bus timetable (GTFS)",
            "layer_type": "transit",
            **common,
        },
    ]
    for entry in metadata:
        if entry["layer_type"] in ("groups", "services", "transit"):
            entry["version"] = UNCHANGED_VERSION
    (out / "sources.json").write_text(json.dumps(metadata, indent=1) + "\n", encoding="utf-8")


def origin_rows() -> list[tuple[str, str, str, str, float]]:
    """Origins of every spatial unit: ``(origin_id, unit_id, name, node_id, population_share)``.

    A and B have the demo's settlements (DP-001: A5 has a village and a hamlet); every other unit
    has one origin, on its node, with all its residents.
    """
    rows = [
        (oid, uid, name, node, share) for oid, uid, name, node, _, _, share, _ in demo.SETTLEMENTS
    ]
    rows += [
        (f"{uid}-1", uid, f"Settlement {uid} (fictional)", f"N-{uid}", 1.0)
        for uid in ("C1", "C2", "D1", "D2")
    ]
    village = dict(zip(POSTAL_NODES, _village_names(), strict=True))
    rows += [(oid, uid, village[node], node, 1.0) for oid, uid, node in POSTAL_ORIGINS]
    return rows


def _village_names() -> list[str]:
    """Name of the settlement at each node of :data:`POSTAL_NODES` (N-OIK-4E: OIK-4)."""
    names = {code: name for code, name, _ in SETTLEMENT_AREAS}
    return [names[node.removeprefix("N-").rstrip("EF")] for node in POSTAL_NODES]


def write_origins(out: Path) -> None:
    """Write the two versions of the origins source (#194)."""
    out.mkdir(parents=True, exist_ok=True)
    nodes = _nodes()
    for file, left_out in (("origins.gpkg", None), ("origins-incomplete.gpkg", WITHOUT_ORIGIN)):
        write_geopackage(
            out / file,
            [demo.GREEK_GRID],
            [
                (
                    "origins",
                    "POINT",
                    demo.SRID,
                    "Synthetic origins of the spatial units",
                    (
                        ("origin_id", "TEXT"),
                        ("unit_id", "TEXT"),
                        ("name", "TEXT"),
                        ("node_id", "TEXT"),
                        ("population_share", "REAL"),
                    ),
                    [
                        ({"type": "Point", "coordinates": list(_xy(*nodes[row[3]]))}, list(row))
                        for row in origin_rows()
                        if row[1] != left_out
                    ],
                )
            ],
            f"{GENERATED}T00:00:00.000Z",
            reproducible=True,
        )


def _facility_rows(
    facilities: Iterable[tuple[str, str, str, str, tuple[float, float]]],
    *,
    quality: str = "verified_by_municipality",
    capacity: dict[tuple[str, str], tuple[float, float, float]] | None = None,
) -> list[dict[str, Any]]:
    """Rows of the import template: one row per facility and service."""
    rows = []
    for ext, name, ftype, mun, (x_km, y_km) in facilities:
        x, y = _xy(x_km, y_km)
        services = [s for s in demo.FACILITY_SERVICES if s[0] == _demo_id(name)]
        for _, sid, places, staff, throughput in services or [("", "S-SD", 4, 1, 40)]:
            places, staff, throughput = (capacity or {}).get(
                (ext, sid), (places, staff, throughput)
            )
            fid = _demo_id(name)
            hours, _, declared, *levels = demo.FACILITY_CAPACITY.get((fid, sid), ESTIMATED_CAPACITY)
            fields = (hours, SERVICE_HOURS.get((fid, sid), ""), declared, *levels)
            rows.append(
                {
                    "facility_id": "",
                    "external_id": ext,
                    "name": name,
                    "municipality": mun,
                    "x": f"{x:.1f}",
                    "y": f"{y:.1f}",
                    "lon": "",
                    "lat": "",
                    "address": "",
                    "facility_type": ftype,
                    "service_id": sid,
                    "places": places,
                    "staff": staff,
                    "throughput": throughput,
                    "throughput_unit": SERVICE_UNIT[sid],
                    **dict(zip(demo.FACILITY_CAPACITY_COLUMNS, fields, strict=True)),
                    "operating_hours": HOURS,
                    "status": "open",
                    "quality": quality,
                    "public_phone": "2100000000",
                    "public_email": "info@example.org",
                    "source": "Synthetic municipal register (fictional)",
                    "notes": "",
                }
            )
    return rows


def _demo_id(name: str) -> str:
    for fid, fname, *_ in demo.FACILITIES:
        if fname == name:
            return fid
    return ""


def _demo_facilities(municipality: str) -> list[tuple[str, str, str, str, tuple[float, float]]]:
    return [
        (f"REG-{fid}", name, ftype, mun, xy)
        for fid, name, ftype, mun, _, _, xy in demo.FACILITIES
        if mun == municipality
    ]


def write_imports(out: Path) -> None:
    """Write the demo facility import files."""
    out.mkdir(parents=True, exist_ok=True)
    _write_dicts(out / "facilities-M-A.csv", _facility_rows(_demo_facilities("M-A")))
    _write_dicts(out / "facilities-M-B.csv", _facility_rows(_demo_facilities("M-B")))

    _write_dicts(  # so that study area E has a facility its neighbour M-F reaches (#274)
        out / "facilities-M-E.csv",
        _facility_rows(
            [("REG-F6", "Service desk 6 (fictional)", "service_desk", "M-E", (163.8, 2.95))]
        ),
    )

    errors = _facility_rows(_demo_facilities("M-A"))
    errors[0]["name"] = ""  # required field missing
    errors[1]["service_id"] = "S-XX"  # unknown service type
    errors[2]["throughput_unit"] = "visit"  # wrong unit for S-SD (appointment)
    errors[2]["staff_source"] = "survey"  # not a level of the source ladder (OQ-42)
    errors[3]["x"], errors[3]["y"] = f"{_xy(7, 1)[0]:.1f}", f"{_xy(7, 1)[1]:.1f}"  # in M-B
    _write_dicts(out / "facilities-M-A-errors.csv", errors)

    personal = _facility_rows(_demo_facilities("M-A"))
    for row in personal:
        row["contact_person"] = "Maria Example (fictional)"
        row["mobile"] = "6900000000"
    personal[0]["public_phone"] = "6912345678"  # a mobile number in the public phone column
    _write_dicts(
        out / "facilities-M-A-personal.csv",
        personal,
        [*FACILITY_COLUMNS, "contact_person", "mobile"],
    )

    # Update of M-A after the first import: one correction (by hub id) and one new facility.
    update = _facility_rows(
        [("REG-F2", "Service desk 2 (fictional)", "service_desk", "M-A", (5, 2.5))],
        capacity={("REG-F2", "S-SD"): (8, 2, 90)},
    )
    update[0]["facility_id"] = "HF-000002"
    update[0]["notes"] = "Throughput corrected by the municipality (100 -> 90)."
    update += _facility_rows(
        [("REG-F5", "Day centre 5 (fictional)", "day_centre", "M-A", (2.5, 3.0))],
        quality="estimated",
    )
    _write_dicts(out / "facilities-M-A-update.csv", update)


def _write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _write_dicts(
    path: Path, rows: list[dict[str, Any]], columns: Sequence[str] = FACILITY_COLUMNS
) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description="Generate the synthetic hub sources.")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    write_sources(args.out / "sources")
    write_origins(args.out / "origins")
    write_imports(args.out / "imports")
    print(f"wrote {args.out}/sources, {args.out}/origins and {args.out}/imports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
