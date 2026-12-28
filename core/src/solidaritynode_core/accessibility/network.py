"""Directed network: graph per mode, travel times in a stated direction (ADR 0024; Spec 01 §4.3).

An edge is drawn from ``from_node`` to ``to_node`` and has a travel time per mode in each
direction (:class:`~solidaritynode_core.model.NetworkEdge`). A scenario closes an edge in both
directions or in one, with the INSPIRE ``LinkDirectionValue`` values relative to the edge's
drawing order. Travel times always name their direction: services where the client travels use
``to_facility`` (unit → facility), services where the staff travels use ``from_facility``
(facility → unit; OQ-5, Spec 01 R13).

Walking times in the data are for flat ground. The graph multiplies each walking edge's minutes
by the slope factor of the direction walked (:func:`~.slope.slope_factor`; OQ-36), once, so
every search on foot includes the slope: travel times, routes and the buffer.

Searches start from the facilities, which are few: towards a facility they run on the reversed
graph, so one search per facility gives the time from every node.
"""

from __future__ import annotations

import itertools
from collections.abc import Hashable, Iterable, Mapping
from typing import Literal

import networkx as nx

from solidaritynode_core.accessibility.slope import slope_factor
from solidaritynode_core.model.entities import TransportMode
from solidaritynode_core.model.study_area import NetworkEdge, NodeId

__all__ = [
    "ClosureDirection",
    "ReachProblem",
    "TravelDirection",
    "directed_graph",
    "nearest_times",
    "reach_problems",
    "shortest_route",
    "strong_components",
    "travel_times",
]

type ClosureDirection = Literal["bothDirections", "inDirection", "inOppositeDirection"]
"""Which direction of an edge a closure applies to (INSPIRE ``LinkDirectionValue``; ADR 0024)."""

type TravelDirection = Literal["to_facility", "from_facility"]
"""Direction of a travel time: unit → facility (client travels) or facility → unit (staff)."""

type ReachProblem = Literal["no_return", "no_exit", "disconnected"]
"""How a node stands to the main network of a mode (ADR 0024, connectivity check):
``no_return`` it reaches the main network but cannot be reached from it, ``no_exit`` the
reverse, ``disconnected`` neither."""

_FORWARD_CLOSED = ("bothDirections", "inDirection")
_BACKWARD_CLOSED = ("bothDirections", "inOppositeDirection")


def directed_graph(
    edges: Iterable[NetworkEdge],
    mode: TransportMode,
    closed: Mapping[str, ClosureDirection] | None = None,
) -> nx.DiGraph[NodeId]:
    """Return the directed graph of ``mode`` with edge weights in minutes (ADR 0024).

    On foot each edge takes its minutes on flat ground times the slope factor of the direction
    walked, uphill or downhill; an edge without a slope counts as flat (Spec 01 R13; OQ-36).

    Args:
        edges: Network edges.
        mode: Transport mode whose times are used.
        closed: Edge id → closed direction (``bothDirections``, ``inDirection`` or
            ``inOppositeDirection``, relative to ``from_node`` → ``to_node``). Edges not listed
            are open.

    Returns:
        A ``networkx.DiGraph`` holding every edge end node, with an arc per direction that can
        be travelled by ``mode``, attributes ``weight`` (minutes) and ``edge_id`` (the network
        edge it comes from). Parallel edges keep the shorter time.
    """
    closures = closed or {}
    graph: nx.DiGraph[NodeId] = nx.DiGraph()
    for edge in edges:
        graph.add_nodes_from((edge.from_node, edge.to_node))
        shut = closures.get(edge.id)
        arcs = (
            (edge.from_node, edge.to_node, edge.minutes(mode), shut in _FORWARD_CLOSED, 1),
            (
                edge.to_node,
                edge.from_node,
                edge.minutes(mode, forward=False),
                shut in _BACKWARD_CLOSED,
                -1,
            ),
        )
        for start, end, minutes, is_closed, way in arcs:
            if minutes is None or is_closed:
                continue
            if mode is TransportMode.WALK and edge.slope_pct is not None:
                minutes *= slope_factor(way * edge.slope_pct / 100)
            if graph.has_edge(start, end) and graph.edges[start, end]["weight"] <= minutes:
                continue  # a parallel edge that is at least as quick stays
            graph.add_edge(start, end, weight=minutes, edge_id=edge.id)
    return graph


def _search_graph(graph: nx.DiGraph[NodeId], direction: TravelDirection) -> nx.DiGraph[NodeId]:
    """The graph to search from facilities: reversed for times towards them."""
    if direction == "to_facility":
        return graph.reverse(copy=False)
    if direction == "from_facility":
        return graph
    raise ValueError(f"unknown travel direction {direction!r}")


def travel_times[O: Hashable, F: Hashable](
    graph: nx.DiGraph[NodeId],
    origins: Mapping[O, NodeId],
    facilities: Mapping[F, NodeId],
    direction: TravelDirection,
) -> dict[tuple[O, F], float]:
    """Return shortest travel times between origins and facilities in one direction.

    Spec 01 §4.3 (travel time ``T_if^{g,m}``, R13), ADR 0024. One Dijkstra search per facility:
    on the reversed graph for ``to_facility``, on the graph itself for ``from_facility``.

    Args:
        graph: Directed graph of one mode (:func:`directed_graph`), weights in minutes.
        origins: Origin id (for example a spatial unit) → its network node.
        facilities: Facility id → its network node.
        direction: ``to_facility`` (origin → facility, the client travels) or
            ``from_facility`` (facility → origin, the staff travels; OQ-5).

    Returns:
        Minutes per ``(origin, facility)``; pairs that cannot be reached are absent.
    """
    search = _search_graph(graph, direction)
    times: dict[tuple[O, F], float] = {}
    for facility, node in facilities.items():
        if node not in search:
            continue
        reached = nx.single_source_dijkstra_path_length(search, node, weight="weight")
        for origin, start in origins.items():
            if start in reached:
                times[(origin, facility)] = float(reached[start])
    return times


def shortest_route(graph: nx.DiGraph[NodeId], start: NodeId, end: NodeId) -> tuple[str, ...] | None:
    """Return the network edges of the quickest route from ``start`` to ``end``, in order.

    Spec 01 §4.3 (the path behind ``T_if^{g,m}``), ADR 0024: the same weights as
    :func:`travel_times`, so the minutes along the route equal the travel time. Shown on maps
    (Find a service, ADR 0025); ties between equally quick routes are broken by networkx.

    Args:
        graph: Directed graph of one mode (:func:`directed_graph`).
        start: Node the route leaves from.
        end: Node the route arrives at.

    Returns:
        Edge ids along the route (empty when ``start`` is ``end``), or ``None`` when ``end``
        cannot be reached from ``start``.
    """
    if start not in graph or end not in graph:
        return None
    try:
        nodes = nx.dijkstra_path(graph, start, end, weight="weight")
    except nx.NetworkXNoPath:
        return None
    return tuple(str(graph.edges[a, b]["edge_id"]) for a, b in itertools.pairwise(nodes))


def nearest_times[O: Hashable](
    graph: nx.DiGraph[NodeId],
    origins: Mapping[O, NodeId],
    facility_nodes: Iterable[NodeId],
    direction: TravelDirection,
) -> dict[O, float]:
    """Return the time between each origin and its nearest facility, in one search.

    ADR 0024: a multi-source Dijkstra from all facility nodes at once (on the reversed graph for
    ``to_facility``), so the cost does not grow with the number of facilities.

    Args:
        graph: Directed graph of one mode (:func:`directed_graph`), weights in minutes.
        origins: Origin id → its network node.
        facility_nodes: Network nodes of the facilities to consider (for example those that
            offer one service).
        direction: ``to_facility`` or ``from_facility`` (see :func:`travel_times`).

    Returns:
        Minutes per origin; origins that reach no facility are absent.
    """
    search = _search_graph(graph, direction)
    sources = {node for node in facility_nodes if node in search}
    if not sources:
        return {}
    reached = nx.multi_source_dijkstra_path_length(search, sources, weight="weight")
    return {origin: float(reached[node]) for origin, node in origins.items() if node in reached}


def reach_problems[N: Hashable](
    graph: nx.DiGraph[NodeId], nodes: Mapping[N, NodeId]
) -> dict[N, ReachProblem]:
    """Return the named nodes that are not in the main network of ``graph``, and how (ADR 0024).

    The main network is the largest strongly connected component: from each of its nodes every
    other can be reached, respecting one-way edges (ties go to the component with the smallest
    node id). A node outside it may still reach it (``no_return``: it can leave but not come
    back), be reached from it (``no_exit``), or neither (``disconnected``; also a node not in
    the graph). The hub base step and the package checks report these as warnings, since real
    data near the edge of a study area has such cases.

    Args:
        graph: Directed graph of one mode (:func:`directed_graph`).
        nodes: Name (for example a spatial unit or facility id) → its network node.

    Returns:
        Name → problem, for the named nodes outside the main network only.
    """
    components = list(nx.strongly_connected_components(graph))
    if not components:
        return dict.fromkeys(nodes, "disconnected")
    main = min(components, key=lambda c: (-len(c), min(c)))
    anchor = min(main)
    reaches_main = nx.ancestors(graph, anchor) | main
    reached_from_main = nx.descendants(graph, anchor) | main
    problems: dict[N, ReachProblem] = {}
    for name, node in nodes.items():
        if node in main:
            continue
        if node in reaches_main:
            problems[name] = "no_return"
        elif node in reached_from_main:
            problems[name] = "no_exit"
        else:
            problems[name] = "disconnected"
    return problems


def strong_components(graph: nx.DiGraph[NodeId]) -> int:
    """Return the number of strongly connected components of ``graph`` (ADR 0024 check)."""
    return sum(1 for _ in nx.strongly_connected_components(graph))
