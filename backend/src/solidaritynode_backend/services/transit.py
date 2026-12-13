"""Public transport lines of a data version, for screens (schema 2.1, #64; OQ-52).

The package carries a GTFS subset (routes, trips, stop times, calendar) and the
``transit_stops`` layer. This module only summarises it: which lines run, through which stops
and on which days. Travel times by timetable are computed by the model (#94).
"""

from __future__ import annotations

from typing import Any

from solidaritynode_backend.services.packages import GTFS_DAYS

__all__ = ["DAY_CODES", "transit_lines"]

DAY_CODES = ("mo", "tu", "we", "th", "fr", "sa", "su")


def transit_lines(
    tables: dict[str, list[dict[str, Any]]], stop_names: dict[str, str]
) -> list[dict[str, Any]]:
    """Summarise every line: its stops (outward direction, in order), days and number of trips.

    Args:
        tables: Rows of ``transit_routes``, ``transit_trips``, ``transit_stop_times`` and
            ``transit_calendar`` (absent tables: no lines).
        stop_names: Stop id → name, from the ``transit_stops`` layer.

    Returns:
        One dict per route, in route order: ``route_id``, ``short_name``, ``long_name``,
        ``days`` (codes ``mo`` … ``su`` on which at least one trip runs), ``trips_per_week``
        (the trips of a week in which every calendar runs on its days) and
        ``stops`` (``stop_id`` and ``name``, along the longest trip of direction 0, or of any
        direction when there is no direction 0).
    """
    calendar = {
        row["service_id"]: [c for c, d in zip(DAY_CODES, GTFS_DAYS, strict=True) if row[d] == "1"]
        for row in tables.get("transit_calendar", [])
    }
    calls: dict[str, list[tuple[int, str]]] = {}
    for row in tables.get("transit_stop_times", []):
        calls.setdefault(row["trip_id"], []).append(
            (int(float(row["stop_sequence"])), row["stop_id"])
        )
    out = []
    for route in tables.get("transit_routes", []):
        rid = route["route_id"]
        trips = [t for t in tables.get("transit_trips", []) if t["route_id"] == rid]
        days = {d for t in trips for d in calendar.get(t["service_id"], [])}
        outward = [t for t in trips if t.get("direction_id", "0") in ("0", "")] or trips
        longest = max(outward, key=lambda t: len(calls.get(t["trip_id"], [])), default=None)
        stops = [] if longest is None else [s for _, s in sorted(calls.get(longest["trip_id"], []))]
        out.append(
            {
                "route_id": rid,
                "short_name": route.get("route_short_name", ""),
                "long_name": route.get("route_long_name", ""),
                "days": [d for d in DAY_CODES if d in days],
                "trips_per_week": sum(len(calendar.get(t["service_id"], [])) for t in trips),
                "stops": [{"stop_id": s, "name": stop_names.get(s, s)} for s in stops],
            }
        )
    return out
