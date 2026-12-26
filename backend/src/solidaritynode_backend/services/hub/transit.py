"""Public transport: a GTFS feed into a study area's package (DP-007; #195, OQ-52, OQ-59, R11).

A ``transit`` source is a GTFS feed (a ``.zip``). Registering it checks its structure only
(:func:`inspect_feed`): the files the package needs, their columns, and a weekly calendar. A
feed with only ``calendar_dates.txt`` is refused: it gives no typical week, which the method
averages over (OQ-52).

Publishing a package converts the latest feed (:func:`convert_feed`), **keeping the timetable**
(departure times, both directions, the days each trip runs):

1. every stop a trip calls at is projected to the hub CRS; a stop outside the spatial units of
   the package (core and buffer) is left out;
2. a stop is kept when it can be placed on a walking edge of the package: one within
   ``hub_transit_max_link_m`` of its position, whatever the distance to the edge's nodes
   (OQ-59, #292). A stop with no such edge is reported and left out (likely on a road missing
   from the network data). The package carries the stop's position only: the model computes
   the walk between the stop and the network from it (#94);
3. a trip keeps its calls at the kept stops, with their times and ``stop_sequence``; a trip
   with fewer than two is left out, and so is a trip whose service runs only on the dates of
   ``calendar_dates.txt`` (not in a typical week);
4. ``calendar_dates.txt`` rows of the kept services are copied as they are (the model does not
   read them yet);
5. a stop of an earlier version that is no longer kept stays in the package, closed
   (``valid_to``), as packages never drop features.

The stops become the layer ``transit_stops``; the timetable the tables of ``transit/`` (ADR
0013).
"""

from __future__ import annotations

import csv
import io
import struct
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from solidaritynode_backend.gpkg import GeoPackageError, read_geopackage
from solidaritynode_backend.services.hub.common import TRANSIT_NOTE, Check, HubError, check
from solidaritynode_backend.services.packages import GTFS_DAYS

__all__ = [
    "GTFS_FILES",
    "TransitResult",
    "convert_feed",
    "inspect_feed",
    "previous_stops",
    "walking_edges",
]

GTFS_FILES: dict[str, tuple[str, ...]] = {
    "stops.txt": ("stop_id", "stop_lat", "stop_lon"),
    "routes.txt": ("route_id", "route_type"),
    "trips.txt": ("route_id", "service_id", "trip_id"),
    "stop_times.txt": ("trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"),
    "calendar.txt": ("service_id", *GTFS_DAYS, "start_date", "end_date"),
}
"""Files every feed needs and their required columns (GTFS Schedule reference)."""
CALENDAR_DATES = ("service_id", "date", "exception_type")
# Package tables: GTFS file → columns written (a column the feed lacks is written empty).
_OUT_COLUMNS = {
    "routes.txt": ("route_id", "route_short_name", "route_long_name", "route_type"),
    "trips.txt": ("route_id", "service_id", "trip_id", "trip_headsign", "direction_id"),
    "stop_times.txt": GTFS_FILES["stop_times.txt"],
    "calendar.txt": GTFS_FILES["calendar.txt"],
    "calendar_dates.txt": CALENDAR_DATES,
}


def _rows(archive: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    raw = archive.read(name)
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HubError("hub.source.not_utf8", file=name) from None
    reader = csv.DictReader(io.StringIO(content, newline=""))
    return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in reader]


def _header(archive: zipfile.ZipFile, name: str) -> list[str]:
    with archive.open(name) as handle:
        first = handle.readline(64 * 1024)
    try:
        return [c.strip() for c in first.decode("utf-8-sig").strip().split(",")]
    except UnicodeDecodeError:
        raise HubError("hub.source.not_utf8", file=name) from None


def inspect_feed(path: Path, file_name: str) -> dict[str, Any]:
    """Check a GTFS feed's structure: required files and columns, and a weekly calendar.

    Raises:
        HubError: If it is not a zip, lacks a file or a column, or has no weekly calendar.
    """
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise HubError("hub.transit.not_zip", file=file_name) from None
    with archive:
        names = set(archive.namelist())
        files: dict[str, int] = {}
        for name, columns in (*GTFS_FILES.items(), ("calendar_dates.txt", CALENDAR_DATES)):
            if name not in names:
                if name == "calendar_dates.txt":
                    continue
                raise HubError("hub.transit.missing_file", file=file_name, name=name)
            if missing := [c for c in columns if c not in _header(archive, name)]:
                raise HubError(
                    "hub.source.missing_columns",
                    file=f"{file_name}/{name}",
                    columns=", ".join(missing),
                )
            files[name] = len(_rows(archive, name))
        if files["calendar.txt"] == 0:
            raise HubError("hub.transit.no_weekly_calendar", file=file_name)
    return {"format": "gtfs", "files": files}


@dataclass
class TransitResult:
    """A feed converted for one package."""

    stops: list[dict[str, Any]] = field(default_factory=list)
    """Features of ``transit_stops`` in the shape of the package's other features."""
    files: dict[str, bytes] = field(default_factory=dict)
    """``transit/<name>.txt`` → CSV bytes."""
    municipalities: set[str] = field(default_factory=set)
    """Municipalities with at least one kept stop (coverage ``transit``)."""
    report: dict[str, Any] = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)


def _csv(header: Sequence[str], rows: Sequence[Mapping[str, str]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows([[r.get(c, "") for c in header] for r in rows])
    return buffer.getvalue().encode("utf-8")


def previous_stops(directory: Path | None) -> list[dict[str, Any]]:
    """Stops of an earlier package version (its ``layers.gpkg``), in feature shape."""
    if directory is None or not (directory / "layers.gpkg").exists():
        return []
    try:
        layer = read_geopackage(directory / "layers.gpkg").get("transit_stops")
    except GeoPackageError:
        return []
    if layer is None:
        return []
    out = []
    for props, wkb in layer.rows:
        if wkb is None:
            continue
        out.append(
            {
                "feature_id": str(props["stop_id"]),
                "municipality_id": props["municipality_id"],
                "properties": {k: props.get(k) for k in ("stop_id", "name")},
                "quality": props["quality"],
                "processing_note": props["processing_note"],
                "valid_from": date.fromisoformat(str(props["valid_from"])),
                "valid_to": date.fromisoformat(str(props["valid_to"]))
                if props.get("valid_to")
                else None,
                "wkb": bytes(wkb),
            }
        )
    return out


def walking_edges(edges: Sequence[Mapping[str, Any]], publish_date: date) -> list[str]:
    """Ids of the edges a stop can be placed on: open on ``publish_date`` and walkable one way.

    A package keeps the closed edges of its earlier versions; no stop is placed on them.
    """
    return sorted(
        str(e["feature_id"])
        for e in edges
        if (e["valid_to"] is None or e["valid_to"] > publish_date)
        and (
            e["properties"].get("travel_time_walk_min") is not None
            or e["properties"].get("travel_time_walk_tf_min") is not None
        )
    )


def convert_feed(
    db: Session,
    path: Path,
    *,
    srid: int,
    quality: str,
    units: Sequence[str],
    walk_edges: Sequence[str],
    max_link_m: float,
    publish_date: date,
    earlier: Sequence[Mapping[str, Any]] = (),
) -> TransitResult:
    """Convert the GTFS feed at ``path`` for a package (see the module docstring).

    Args:
        db: Session (PostGIS projects the stops and finds units and edges).
        path: The feed (``.zip``).
        srid: Hub CRS.
        quality: Quality of the source, given to every stop.
        units: Spatial units of the package.
        walk_edges: Open network edges of the package that can be walked (one way at least).
        max_link_m: Farthest a stop may be from its nearest walking edge, in metres.
        publish_date: Date of the package (``valid_from`` of new stops, ``valid_to`` of stops
            no longer kept).
        earlier: Stops of the previous version (:func:`previous_stops`).
    """
    with zipfile.ZipFile(path) as archive:
        feed = {name: _rows(archive, name) for name in GTFS_FILES}
        names = set(archive.namelist())
        feed["calendar_dates.txt"] = (
            _rows(archive, "calendar_dates.txt") if "calendar_dates.txt" in names else []
        )
    result = TransitResult()
    called = {r["stop_id"] for r in feed["stop_times.txt"]}
    stops = [s for s in feed["stops.txt"] if s["stop_id"] in called]
    placed: dict[str, dict[str, Any]] = {}
    if stops:
        rows = db.execute(
            text(
                "WITH s AS (SELECT * FROM unnest(CAST(:ids AS text[]), CAST(:lon AS float8[]), "
                "CAST(:lat AS float8[])) AS t(stop_id, lon, lat)), "
                "p AS (SELECT stop_id, ST_Transform(ST_SetSRID(ST_MakePoint(lon, lat), 4326), "
                ":srid) AS g FROM s) "
                "SELECT p.stop_id, ST_AsBinary(p.g) AS wkb, ST_X(p.g) AS x, ST_Y(p.g) AS y, "
                "u.municipality_id, ST_Distance(p.g, e.geom) AS dist "
                "FROM p LEFT JOIN LATERAL (SELECT municipality_id FROM hub_features u "
                "WHERE u.layer = 'spatial_units' AND u.feature_id = ANY(:units) "
                "AND ST_Intersects(u.geom, p.g) ORDER BY u.feature_id LIMIT 1) u ON true "
                "LEFT JOIN LATERAL (SELECT geom FROM hub_features e "
                "WHERE e.layer = 'network_edges' AND e.feature_id = ANY(:edges) "
                "ORDER BY e.geom <-> p.g, e.feature_id LIMIT 1) e ON true"
            ),
            {
                "ids": [s["stop_id"] for s in stops],
                "lon": [float(s["stop_lon"]) for s in stops],
                "lat": [float(s["stop_lat"]) for s in stops],
                "srid": srid,
                "units": list(units),
                "edges": list(walk_edges),
            },
        ).mappings()
        placed = {str(r["stop_id"]): dict(r) for r in rows}
    names_of = {s["stop_id"]: s.get("stop_name") or s["stop_id"] for s in stops}
    outside = sorted(sid for sid, r in placed.items() if r["municipality_id"] is None)
    far = sorted(
        (sid, None if r["dist"] is None else round(float(r["dist"])))
        for sid, r in placed.items()
        if r["municipality_id"] is not None and (r["dist"] is None or r["dist"] > max_link_m)
    )
    left_out = set(outside) | {sid for sid, _ in far}
    kept = {sid: r for sid, r in placed.items() if sid not in left_out}
    before = {str(s["feature_id"]): s for s in earlier}
    for sid in sorted(kept):
        r = kept[sid]
        x, y = float(r["x"]), float(r["y"])
        old = before.get(sid)
        result.stops.append(
            {
                "feature_id": sid,
                "municipality_id": r["municipality_id"],
                "properties": {"stop_id": sid, "name": names_of[sid]},
                "quality": quality,
                "processing_note": TRANSIT_NOTE,
                "valid_from": old["valid_from"] if old else publish_date,
                "valid_to": None,
                "wkb": bytes(r["wkb"]),
                "x0": x,
                "x1": x,
                "y0": y,
                "y1": y,
                "gtype": "POINT",
            }
        )
        result.municipalities.add(str(r["municipality_id"]))
    closed = []
    for sid, old in sorted(before.items()):
        if sid in kept:
            continue
        closed.append(sid)
        result.stops.append(_closed(old, publish_date))

    weekly = {c["service_id"] for c in feed["calendar.txt"]}
    dates_only = [t["trip_id"] for t in feed["trips.txt"] if t["service_id"] not in weekly]
    calls: dict[str, list[dict[str, str]]] = {}
    for row in feed["stop_times.txt"]:
        if row["stop_id"] in kept:
            calls.setdefault(row["trip_id"], []).append(row)
    trips = [
        t
        for t in feed["trips.txt"]
        if t["service_id"] in weekly and len(calls.get(t["trip_id"], [])) >= 2
    ]
    trip_ids = {t["trip_id"] for t in trips}
    routes = [r for r in feed["routes.txt"] if r["route_id"] in {t["route_id"] for t in trips}]
    services = {t["service_id"] for t in trips}
    stop_times = sorted(
        (row for tid in trip_ids for row in calls[tid]),
        key=lambda r: (r["trip_id"], int(float(r["stop_sequence"]))),
    )
    if trips:
        result.files = {
            "transit/routes.txt": _csv(_OUT_COLUMNS["routes.txt"], routes),
            "transit/trips.txt": _csv(_OUT_COLUMNS["trips.txt"], trips),
            "transit/stop_times.txt": _csv(_OUT_COLUMNS["stop_times.txt"], stop_times),
            "transit/calendar.txt": _csv(
                _OUT_COLUMNS["calendar.txt"],
                [c for c in feed["calendar.txt"] if c["service_id"] in services],
            ),
        }
        exceptions = [c for c in feed["calendar_dates.txt"] if c["service_id"] in services]
        if exceptions:
            result.files["transit/calendar_dates.txt"] = _csv(
                _OUT_COLUMNS["calendar_dates.txt"], exceptions
            )
    result.report = {
        "stops_in_feed": len(stops),
        "stops_kept": len(kept),
        "stops_outside": outside,
        "stops_far": [{"stop_id": sid, "distance_m": d} for sid, d in far],
        "stops_closed": closed,
        "routes": len(routes),
        "trips_kept": len(trips),
        "trips_in_feed": len(feed["trips.txt"]),
        "trips_dates_only": len(dates_only),
    }
    result.checks.append(
        check(
            "hub.transit.summary",
            "info",
            stops=len(kept),
            routes=len(routes),
            trips=len(trips),
        )
    )
    if outside:
        result.checks.append(
            check("hub.transit.outside", "info", count=len(outside), stops=", ".join(outside))
        )
    if far:
        result.checks.append(
            check(
                "hub.transit.far",
                "warning",
                count=len(far),
                limit=round(max_link_m),
                stops=", ".join(sid if d is None else f"{sid} ({d} m)" for sid, d in far),
            )
        )
    if dates_only:
        result.checks.append(check("hub.transit.dates_only", "warning", count=len(dates_only)))
    return result


def _closed(old: Mapping[str, Any], publish_date: date) -> dict[str, Any]:
    """An earlier stop kept in the package, closed on ``publish_date`` unless already closed."""
    wkb = bytes(old["wkb"])
    # Point WKB: byte order, type, then x and y as doubles.
    order = "<" if wkb[0] == 1 else ">"
    x, y = struct.unpack(f"{order}dd", wkb[5:21])
    return {
        **old,
        "valid_to": old["valid_to"] or publish_date,
        "wkb": wkb,
        "x0": x,
        "x1": x,
        "y0": y,
        "y1": y,
        "gtype": "POINT",
    }
