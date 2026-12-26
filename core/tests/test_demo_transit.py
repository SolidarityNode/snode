"""The public transport of the demo dataset and its hand-checked round trips (#64; OQ-52, R11).

The demo carries a GTFS subset (``gtfs/``: stops, routes, trips, stop times, calendar), the
link of every stop to the walking network for the hand checks (``transit_stop_links.csv``;
packages carry the position only, OQ-59) and hand-checked round trips at every examined time
(``hand_check_transit.csv``). The search below is test code that
re-derives the table from the GTFS files with the conventions of DP-001; it is not a method of
``core`` (the model reads timetables in #94).
"""

from __future__ import annotations

import math
from collections import defaultdict

import pytest

from tests.fixtures import demo

pytestmark = pytest.mark.skipif(not demo.DEMO_DIR.exists(), reason="demo dataset not present")

DAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
GTFS_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
STEP = 30  # minutes between examined times (OQ-52 point 1)


def _minutes(text: str) -> int:
    return int(text[:2]) * 60 + int(text[3:5])


def _hours(text: str) -> dict[str, list[tuple[int, int]]]:
    out: dict[str, list[tuple[int, int]]] = {}
    for rule in text.split("; "):
        span, interval = rule.split(" ")
        first, _, last = span.partition("-")
        start, end = (_minutes(t) for t in interval.split("-"))
        for k in range(DAYS.index(first), DAYS.index(last or first) + 1):
            out.setdefault(DAYS[k], []).append((start, end))
    return out


def _weight(t: float, t0: float) -> float:
    if t > t0:
        return 0.0
    edge = math.exp(-0.5)
    return (math.exp(-0.5 * (t / t0) ** 2) - edge) / (1 - edge)


def _gtfs(name: str) -> list[dict[str, str]]:
    return demo.read_csv(f"gtfs/{name}")


def test_the_gtfs_subset_is_consistent() -> None:
    stops = {s["stop_id"] for s in _gtfs("stops.txt")}
    routes = {r["route_id"]: r for r in _gtfs("routes.txt")}
    calendar = {c["service_id"]: c for c in _gtfs("calendar.txt")}
    trips = {t["trip_id"]: t for t in _gtfs("trips.txt")}
    assert {r["route_type"] for r in routes.values()} == {"3"}  # bus
    assert all(t["route_id"] in routes and t["service_id"] in calendar for t in trips.values())
    calls: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in _gtfs("stop_times.txt"):
        assert row["stop_id"] in stops
        calls[row["trip_id"]].append(row)
    assert set(calls) == set(trips)
    for trip, rows in calls.items():
        rows.sort(key=lambda r: int(r["stop_sequence"]))
        times = [_minutes(r["departure_time"]) for r in rows]
        assert times == sorted(times), trip
        assert all(r["arrival_time"] <= r["departure_time"] for r in rows)
    # Both directions on every line, and one line that does not run every weekday.
    assert {(t["route_id"], t["direction_id"]) for t in trips.values()} == {
        (r, d) for r in routes for d in ("0", "1")
    }
    days = {t["route_id"]: set() for t in trips.values()}
    for t in trips.values():
        days[t["route_id"]] |= {d for d in GTFS_DAYS if calendar[t["service_id"]][d] == "1"}
    assert days["L2"] == {"monday", "wednesday", "friday"}


def test_every_stop_is_linked_to_the_walking_network_at_its_distance() -> None:
    """The link minutes fit the distance at 12 min per km (DP-001), and every stop has one."""
    nodes = {
        n["node_id"]: (float(n["x"]), float(n["y"])) for n in demo.read_csv("network_nodes.csv")
    }
    links = {r["stop_id"]: r for r in demo.read_csv("transit_stop_links.csv")}
    assert set(links) == {s["stop_id"] for s in _gtfs("stops.txt")}
    walk_nodes = {
        n
        for e in demo.read_csv("network_edges.csv")
        if e["mode"] == "walk"
        for n in (e["from_node_id"], e["to_node_id"])
    }
    for sid, link in links.items():
        assert link["node_id"] in nodes, sid
        assert link["node_id"] in walk_nodes, sid
        assert 0 < float(link["walk_min"]) <= 5, sid
    # The stops lie in the fictional study area (open sea, about 35° N 20° E).
    for s in _gtfs("stops.txt"):
        assert 34.9 < float(s["stop_lat"]) < 35.1
        assert 19.9 < float(s["stop_lon"]) < 20.1


def _recompute() -> list[tuple[str, ...]]:
    links = {
        r["stop_id"]: (r["node_id"], float(r["walk_min"]))
        for r in demo.read_csv("transit_stop_links.csv")
    }
    calendar = {c["service_id"]: c for c in _gtfs("calendar.txt")}
    trip_days = {t["trip_id"]: calendar[t["service_id"]] for t in _gtfs("trips.txt")}
    calls: dict[str, list[tuple[int, str, int]]] = defaultdict(list)
    for row in _gtfs("stop_times.txt"):
        calls[row["trip_id"]].append(
            (int(row["stop_sequence"]), row["stop_id"], _minutes(row["departure_time"]))
        )
    hours = {
        (r["facility_id"], r["service_id"]): r["opening_hours"]
        for r in demo.read_csv("facility_services.csv")
    }
    visit = {
        r["service_id"]: int(r["visit_length_min"])
        for r in demo.read_csv("parameters/services.csv")
    }
    t0 = next(
        float(r["most_likely"])
        for r in demo.read_csv("parameters/values.csv")
        if r["parameter"] == "t0" and r["mode"] == "public_transport" and not r["group_id"]
    )
    facility_node = {f["facility_id"]: f["node_id"] for f in demo.read_layer("facilities")}
    cases = sorted(
        {
            (r["unit_id"], r["facility_id"], r["service_id"])
            for r in demo.read_csv("hand_check_transit.csv")
        }
    )
    out: list[tuple[str, ...]] = []
    for unit, facility, service in cases:
        home, fnode = f"N-{unit}", facility_node[facility]
        weights = []
        for d, day in enumerate(DAYS):
            rides = [
                (a, dep, b, arr)
                for trip, stops in calls.items()
                if trip_days[trip][GTFS_DAYS[d]] == "1"
                for k, (_, a, dep) in enumerate(sorted(stops))
                for _, b, arr in sorted(stops)[k + 1 :]
            ]
            for start, end in _hours(hours[(facility, service)]).get(day, []):
                for tau in range(start, end - visit[service] + 1, STEP):
                    done = tau + visit[service]
                    outward = [
                        tau - (dep - links[a][1])
                        for a, dep, b, arr in rides
                        if links[a][0] == home and links[b][0] == fnode and arr + links[b][1] <= tau
                    ]
                    back = [
                        arr + links[b][1] - done
                        for a, dep, b, arr in rides
                        if links[a][0] == fnode
                        and links[b][0] == home
                        and dep >= done + links[a][1]
                    ]
                    o = min(outward, default=None)
                    r = min(back, default=None)
                    total = None if o is None or r is None else o + r
                    w = 0.0 if total is None else _weight(total, t0)
                    weights.append(w)
                    out.append(
                        (
                            unit,
                            facility,
                            service,
                            day,
                            f"{tau // 60:02d}:{tau % 60:02d}",
                            *("" if v is None else f"{v:g}" for v in (o, r, total)),
                            f"{w:.6f}",
                        )
                    )
        out.append(
            (
                unit,
                facility,
                service,
                "week",
                "mean",
                "",
                "",
                "",
                f"{sum(weights) / len(weights):.6f}",
            )
        )
    return out


def test_the_hand_check_table_follows_from_the_timetable() -> None:
    table = [tuple(r.values()) for r in demo.read_csv("hand_check_transit.csv")]
    assert table == _recompute()


def _row(unit: str, day: str, time: str) -> dict[str, str]:
    return next(
        r
        for r in demo.read_csv("hand_check_transit.csv")
        if (r["unit_id"], r["day"], r["examined_time"]) == (unit, day, time)
    )


def test_frequent_buses_both_ways_until_the_last_bus_back() -> None:
    """A1 → F1 (desk, Mo–Fr 08:00–20:00, visit 30 min), town bus every 30 min until 19:15.

    At 08:00: leave home 07:29 (1 min to the stop, bus 07:30, at F1 07:38, 1 min on foot): 31
    min; after the visit at 08:30, bus 08:45, home 08:54: 24 min; round trip 55 min, weight
    w(55) with the central T0 of 90 min = 0.567105. At 19:00 no bus leaves after 19:31: weight 0.
    """
    first = _row("A1", "Mo", "08:00")
    assert (first["outward_min"], first["return_min"], first["round_trip_min"]) == (
        "31",
        "24",
        "55",
    )
    assert float(first["weight"]) == pytest.approx(_weight(55, 90), abs=1e-6)
    assert float(first["weight"]) == pytest.approx(0.567105, abs=1e-6)
    late = _row("A1", "Mo", "19:00")
    assert (late["return_min"], late["weight"]) == ("", "0.000000")
    # 22 of the 24 examined times of each weekday have a return; Saturday the desk is closed.
    assert float(_row("A1", "week", "mean")["weight"]) == pytest.approx(
        22 / 24 * 0.567105, abs=1e-6
    )


def test_the_village_bus_returns_hours_later_or_not_at_all() -> None:
    """A4 → F2 (desk, Mo–Fr 08:00–18:00), village bus on Mo, We, Fr.

    The bus goes down at 07:30 and 10:00 and back up at 11:00 and 13:30.

    At 08:00 the bus back comes at 11:04 (F2), home 11:27: a return of 177 min, round trip 210,
    weight 0. At 10:30 (bus down 10:00, at F2 10:21): 33 + 27 = 60 min, weight w(60) = 0.493575.
    After 13:03 there is no bus back. On Tuesday and Thursday no bus runs.
    """
    early = _row("A4", "Mo", "08:00")
    assert (early["outward_min"], early["return_min"], early["weight"]) == ("33", "177", "0.000000")
    best = _row("A4", "We", "10:30")
    assert (best["round_trip_min"], best["weight"]) == ("60", "0.493575")
    assert _row("A4", "Fr", "13:30")["return_min"] == ""
    assert _row("A4", "Tu", "10:30")["outward_min"] == ""
    # One good time on each of three days, out of 20 examined times on each of five days.
    assert float(_row("A4", "week", "mean")["weight"]) == pytest.approx(
        3 * 0.493575 / 100, abs=1e-6
    )
