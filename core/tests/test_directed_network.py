"""Directed network: one-way edges, times per direction, searches from facilities (ADR 0024)."""

from __future__ import annotations

import networkx as nx
import pytest

from solidaritynode_core.accessibility import (
    TravelDirection,
    directed_graph,
    nearest_times,
    reach_problems,
    shortest_route,
    strong_components,
    travel_times,
)
from solidaritynode_core.model import TransportMode
from solidaritynode_core.model.study_area import NetworkEdge
from solidaritynode_core.validation.diagnostic import shortest_travel_times
from tests.fixtures import packages

WALK, CAR = TransportMode.WALK, TransportMode.CAR

# A known-answer network, drawn as  U --E1-- M --E2-- F, with a detour U --E3-- F.
#   E1: walk 5 both ways; car 2 from U to M only (one-way).
#   E2: walk 10 from M to F, 4 from F to M (downhill and uphill differ); car 3 both ways.
#   E3: walk 30 both ways; car only from F to U (one-way against the drawing order).
EDGES = (
    NetworkEdge("E1", "U", "M", {WALK: 5, CAR: 2}, reverse_travel_time_min={CAR: None}),
    NetworkEdge("E2", "M", "F", {WALK: 10, CAR: 3}, reverse_travel_time_min={WALK: 4}),
    NetworkEdge("E3", "U", "F", {WALK: 30}, reverse_travel_time_min={CAR: 7}),
)
ORIGINS = {"unit": "U"}
FACILITIES = {"facility": "F"}


def test_an_edge_without_reverse_times_is_the_same_both_ways() -> None:
    edge = NetworkEdge("E", "a", "b", {WALK: 6})
    assert edge.minutes(WALK) == edge.minutes(WALK, forward=False) == 6
    assert edge.minutes(CAR) is None


def test_reverse_times_one_way_and_against_the_drawing_order() -> None:
    e1, e2, e3 = EDGES
    assert (e1.minutes(CAR), e1.minutes(CAR, forward=False)) == (2, None)
    assert (e2.minutes(WALK), e2.minutes(WALK, forward=False)) == (10, 4)
    assert (e2.minutes(CAR), e2.minutes(CAR, forward=False)) == (3, 3)  # mode not in the map
    assert (e3.minutes(CAR), e3.minutes(CAR, forward=False)) == (None, 7)


def test_negative_reverse_time_is_refused() -> None:
    with pytest.raises(ValueError, match="reverse travel time"):
        NetworkEdge("E", "a", "b", {WALK: 1}, reverse_travel_time_min={WALK: -1})


def test_directed_graph_has_an_arc_per_passable_direction() -> None:
    car = directed_graph(EDGES, CAR)
    assert set(car.edges) == {("U", "M"), ("M", "F"), ("F", "M"), ("F", "U")}
    walk = directed_graph(EDGES, WALK)
    assert walk.edges["M", "F"]["weight"] == 10
    assert walk.edges["F", "M"]["weight"] == 4


def test_times_to_and_from_the_facility_differ() -> None:
    walk = directed_graph(EDGES, WALK)
    assert travel_times(walk, ORIGINS, FACILITIES, "to_facility") == {("unit", "facility"): 15}
    assert travel_times(walk, ORIGINS, FACILITIES, "from_facility") == {("unit", "facility"): 9}
    car = directed_graph(EDGES, CAR)
    assert travel_times(car, ORIGINS, FACILITIES, "to_facility") == {("unit", "facility"): 5}
    assert travel_times(car, ORIGINS, FACILITIES, "from_facility") == {("unit", "facility"): 7}


def test_a_node_that_reaches_a_facility_but_cannot_return() -> None:
    edges = (NetworkEdge("E", "U", "F", {CAR: 4}, reverse_travel_time_min={CAR: None}),)
    car = directed_graph(edges, CAR)
    assert travel_times(car, ORIGINS, FACILITIES, "to_facility") == {("unit", "facility"): 4}
    assert travel_times(car, ORIGINS, FACILITIES, "from_facility") == {}  # absent: unreachable


def test_closures_in_one_direction_or_both() -> None:
    to: TravelDirection = "to_facility"
    one_way = directed_graph(EDGES, WALK, {"E2": "inDirection"})  # M → F closed
    assert travel_times(one_way, ORIGINS, FACILITIES, to) == {("unit", "facility"): 30}
    other_way = directed_graph(EDGES, WALK, {"E2": "inOppositeDirection"})  # F → M closed
    assert travel_times(other_way, ORIGINS, FACILITIES, to) == {("unit", "facility"): 15}
    assert travel_times(other_way, ORIGINS, FACILITIES, "from_facility") == {
        ("unit", "facility"): 30
    }
    both = directed_graph(EDGES, WALK, {"E2": "bothDirections", "E3": "bothDirections"})
    assert travel_times(both, ORIGINS, FACILITIES, to) == {}


def test_nearest_time_in_one_search_matches_one_search_per_facility() -> None:
    extra = NetworkEdge("E4", "M", "G", {WALK: 2}, reverse_travel_time_min={WALK: 8})
    edges = (*EDGES, extra)
    walk = directed_graph(edges, WALK)
    origins = {"unit": "U", "middle": "M"}
    facilities = {"facility": "F", "other": "G"}
    directions: tuple[TravelDirection, ...] = ("to_facility", "from_facility")
    for direction in directions:
        each = travel_times(walk, origins, facilities, direction)
        expected = {o: min(t for (oo, _), t in each.items() if oo == o) for o in origins}
        assert nearest_times(walk, origins, facilities.values(), direction) == expected
    assert nearest_times(walk, origins, ["F", "G"], "to_facility") == {"unit": 7, "middle": 2}
    assert nearest_times(walk, origins, [], "to_facility") == {}


def test_parallel_edges_keep_the_shorter_time() -> None:
    edges = (NetworkEdge("A", "x", "y", {WALK: 9}), NetworkEdge("B", "x", "y", {WALK: 4}))
    assert directed_graph(edges, WALK).edges["y", "x"]["weight"] == 4


def test_unknown_direction_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown travel direction"):
        travel_times(nx.DiGraph(), {}, {}, "sideways")  # type: ignore[arg-type]


@pytest.mark.parametrize("version", ["1.0.0", "1.1.0"])
def test_diagnostic_times_on_the_demo_packages_are_unchanged(version: str) -> None:
    """Known answer on the demo data (DP-002): every hand-check time holds, both directions."""
    area = packages.load(version)
    assert area.hand_checks
    for check in area.hand_checks:
        computed = shortest_travel_times(
            area, check.mode, check.closed_edges, direction=check.direction
        )
        assert computed[(check.unit, check.facility)] == pytest.approx(check.travel_time_min)


def test_reach_problems_name_nodes_that_cannot_return_or_leave() -> None:
    """ADR 0024 connectivity check: a main network a-b-c, and four nodes around it."""
    edges = (
        NetworkEdge("ab", "a", "b", {CAR: 1}),
        NetworkEdge("bc", "b", "c", {CAR: 1}),
        NetworkEdge("in", "x", "a", {CAR: 1}, reverse_travel_time_min={CAR: None}),  # x → a only
        NetworkEdge("out", "c", "y", {CAR: 1}, reverse_travel_time_min={CAR: None}),  # c → y only
        NetworkEdge("island", "p", "q", {CAR: 1}),  # a separate pair
    )
    car = directed_graph(edges, CAR)
    named = {"U1": "a", "U2": "x", "U3": "y", "U4": "p", "U5": "nowhere"}
    assert reach_problems(car, named) == {
        "U2": "no_return",
        "U3": "no_exit",
        "U4": "disconnected",
        "U5": "disconnected",
    }
    assert reach_problems(directed_graph((), CAR), {"U1": "a"}) == {"U1": "disconnected"}
    assert strong_components(car) == 4  # {a, b, c}, {x}, {y}, {p, q}


def test_on_the_demo_the_one_way_edge_keeps_every_node_in_the_main_network() -> None:
    """E11 is one-way for cars, but B1 and B2 still reach and are reached by other roads."""
    area = packages.load("1.0.0")
    named = {u.id: area.unit_nodes[u.id] for u in area.units}
    for mode in (WALK, CAR):
        assert reach_problems(directed_graph(area.edges, mode), named) == {}


def test_the_quickest_route_lists_its_edges_and_takes_the_travel_time() -> None:
    walk = directed_graph(EDGES, WALK)
    # On foot U → M → F takes 5 + 10 = 15 min, quicker than the 30 min detour E3.
    assert shortest_route(walk, "U", "F") == ("E1", "E2")
    assert travel_times(walk, ORIGINS, FACILITIES, "to_facility") == {("unit", "facility"): 15}
    # Back from F the slope is easier (4 min) and the same two edges are used.
    assert shortest_route(walk, "F", "U") == ("E2", "E1")
    assert shortest_route(walk, "U", "U") == ()


def test_a_closed_or_one_way_edge_changes_the_route_or_leaves_none() -> None:
    walk = directed_graph(EDGES, WALK, {"E1": "bothDirections"})
    assert shortest_route(walk, "U", "F") == ("E3",)
    car = directed_graph(EDGES, CAR)
    # By car E3 runs only from F to U, and E1 only from U to M: F cannot be left towards U via M.
    assert shortest_route(car, "U", "F") == ("E1", "E2")
    assert shortest_route(car, "F", "U") == ("E3",)
    assert shortest_route(car, "U", "nowhere") is None
