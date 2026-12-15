"""Zones of the demo dataset and its hand-checked car times with traffic and parking (#208).

OQ-53 applies a traffic factor to the car time of each edge by the zone type it lies in, and
adds parking minutes once per car trip by the zone type of the destination (the facility for a
client trip, the unit for a staff trip). OQ-54: the zones are polygons of urban, peri_urban or
rural. The demo has three zones (DP-001) and ``hand_check_car_zones.csv``, computed by hand at
the most likely values of the parameter set. The search below is test code that re-derives the
table with NetworkX; it is not a method of ``core`` (the model applies traffic and parking in
#204).
"""

from __future__ import annotations

import sqlite3
import struct
from itertools import pairwise

import networkx as nx
import pytest

from tests.fixtures import demo

pytestmark = pytest.mark.skipif(not demo.DEMO_DIR.exists(), reason="demo dataset not present")

ZONE_TYPES = {"urban", "peri_urban", "rural"}
Box = tuple[float, float, float, float]


def _zone_boxes() -> list[tuple[str, Box]]:
    """``(zone_type, (minx, miny, maxx, maxy))`` of every zone, from the geometry envelope.

    The demo zones are rectangles, so the envelope of the GeoPackage header is the polygon.
    """
    with sqlite3.connect(f"file:{demo.DEMO_DIR / 'demo.gpkg'}?mode=ro", uri=True) as db:
        rows = db.execute("SELECT zone_type, geom FROM zones").fetchall()
    out = []
    for zone_type, blob in rows:
        minx, maxx, miny, maxy = struct.unpack("<dddd", blob[8:40])
        out.append((zone_type, (minx, miny, maxx, maxy)))
    return out


def _inside(x: float, y: float, box: Box, *, strict: bool) -> bool:
    if strict:
        return box[0] < x < box[2] and box[1] < y < box[3]
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def _nodes() -> dict[str, tuple[float, float]]:
    return {
        n["node_id"]: (float(n["x"]), float(n["y"])) for n in demo.read_csv("network_nodes.csv")
    }


def _most_likely(parameter: str) -> dict[str, float]:
    return {
        r["zone_type"]: float(r["most_likely"])
        for r in demo.read_csv("parameters/values.csv")
        if r["parameter"] == parameter
    }


def test_three_zone_types_cover_the_study_area() -> None:
    zones = demo.read_layer("zones")
    assert {z["zone_type"] for z in zones} == ZONE_TYPES
    boxes = [box for _, box in _zone_boxes()]
    area = sum((b[2] - b[0]) * (b[3] - b[1]) for b in boxes)
    assert area == pytest.approx(8_000 * 4_000)  # both municipalities, no overlap


def test_every_edge_lies_in_one_zone_of_its_type() -> None:
    """An edge that crossed a zone boundary was split there (OQ-53): both ends in one zone."""
    nodes, boxes = _nodes(), _zone_boxes()
    edges = [e for e in demo.read_csv("network_edges.csv") if e["mode"] == "car"]
    assert {e["zone_type"] for e in edges} == ZONE_TYPES
    for edge in edges:
        a, b = nodes[edge["from_node_id"]], nodes[edge["to_node_id"]]
        holding = [
            t
            for t, box in boxes
            if _inside(*a, box, strict=False) and _inside(*b, box, strict=False)
        ]
        assert edge["zone_type"] in holding, edge["edge_id"]
    split = {e["edge_id"] for e in edges if e["edge_id"][-1] in "ab"}
    assert split == {"E03a", "E03b", "E06a", "E06b", "E08a", "E08b", "E09a", "E09b"}


def test_units_facilities_and_origins_carry_the_zone_they_lie_in() -> None:
    nodes, boxes = _nodes(), _zone_boxes()

    def zone_at(x: float, y: float) -> str:
        (found,) = [t for t, box in boxes if _inside(x, y, box, strict=True)]
        return found

    for unit in demo.read_layer("spatial_units"):
        assert unit["zone_type"] == zone_at(*nodes[f"N-{unit['unit_id']}"]), unit["unit_id"]
    for facility in demo.read_layer("facilities"):
        assert facility["zone_type"] == zone_at(*nodes[facility["node_id"]]), facility
    for origin in demo.read_layer("origins"):
        assert origin["zone_type"] == zone_at(*nodes[origin["node_id"]]), origin


def test_hand_checked_car_times_with_traffic_and_parking() -> None:
    """Re-derive ``hand_check_car_zones.csv`` (#208; OQ-53), including a route through two zones.

    Car minutes of each edge times the traffic factor of its zone type, shortest path on those
    minutes, then the parking minutes of the destination's zone type once.
    """
    factor, parking = _most_likely("traffic_factor"), _most_likely("parking_min")
    assert set(factor) == set(parking) == ZONE_TYPES
    graph = nx.DiGraph()
    for e in demo.read_csv("network_edges.csv"):
        if e["mode"] != "car":
            continue
        k = factor[e["zone_type"]]
        for a, b, minutes in (
            (e["from_node_id"], e["to_node_id"], e["travel_time_min"]),
            (e["to_node_id"], e["from_node_id"], e["travel_time_tf_min"]),
        ):
            if minutes:
                graph.add_edge(a, b, timed=float(minutes) * k, plain=float(minutes))
    facilities = {f["facility_id"]: f for f in demo.read_layer("facilities")}
    units = {u["unit_id"]: u for u in demo.read_layer("spatial_units")}
    rows = demo.read_csv("hand_check_car_zones.csv")
    assert len(rows) >= 4
    for row in rows:
        facility, unit = facilities[row["facility_id"]], units[row["unit_id"]]
        if row["direction"] == "to_facility":
            start, end, destination = f"N-{row['unit_id']}", facility["node_id"], facility
        else:
            start, end, destination = facility["node_id"], f"N-{row['unit_id']}", unit
        path = nx.dijkstra_path(graph, start, end, weight="timed")
        timed = sum(graph[a][b]["timed"] for a, b in pairwise(path))
        plain = sum(graph[a][b]["plain"] for a, b in pairwise(path))
        assert row["path"] == " > ".join(path)
        assert float(row["network_min"]) == pytest.approx(plain)
        assert float(row["with_traffic_min"]) == pytest.approx(timed)
        assert row["parking_zone_type"] == destination["zone_type"]
        assert float(row["parking_min"]) == parking[destination["zone_type"]]
        assert float(row["car_time_min"]) == pytest.approx(
            timed + parking[row["parking_zone_type"]]
        )
    zones_on_route = {
        r["unit_id"]: {part.split(":")[1] for part in r["edge_zones"].split(" > ")} for r in rows
    }
    assert zones_on_route["A5"] == {"urban", "peri_urban"}  # the route through two zones
    # A5 -> F1 by hand: E08b 2 min x 1.1 + E08a 1 min x 1.3 = 3.5, + 5 min parking in town.
    a5 = next(r for r in rows if r["unit_id"] == "A5")
    assert float(a5["car_time_min"]) == pytest.approx(8.5)
