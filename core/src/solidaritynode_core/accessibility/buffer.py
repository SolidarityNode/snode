"""Study-area buffer by travel time (Spec 01 R2; OQ-28 decision 1; ADR 0013).

The buffer holds what interacts with the municipality through 2SFCA:

(a) the facilities that the municipality's residents reach within the time limit;
(b) the spatial units (their network nodes) that reach those facilities within the limit,
    since their residents compete for the same capacity.

Anything farther away cannot change the municipality's results while every ``T₀`` stays within
the limit. Times are taken by walking and by car (the modes with times on the road network),
in both directions (the client travels to the facility, or the staff travels to the unit;
OQ-5): a feature is in the buffer if any of these is within the limit. Walking times include the
slope of each direction (OQ-36); the mean of both ways, which the access weight takes, is never
below the shorter of them, so the buffer holds everything within the limit by that mean too. The
network nodes on every such route are returned too, so the package can route them.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass

import networkx as nx

from solidaritynode_core.accessibility.network import directed_graph
from solidaritynode_core.model.entities import TransportMode
from solidaritynode_core.model.study_area import NetworkEdge, NodeId

__all__ = ["BUFFER_MODES", "TravelTimeBuffer", "travel_time_buffer"]

BUFFER_MODES = (TransportMode.WALK, TransportMode.CAR)
"""Modes whose network times build the buffer. Public transport by timetable is not used: its
``T₀`` is a round trip (OQ-52) and is not compared with the limit."""


@dataclass(frozen=True, slots=True)
class TravelTimeBuffer[O: Hashable, F: Hashable]:
    """What a travel-time buffer keeps (Spec 01 R2).

    Attributes:
        facilities: Facilities reached from the core origins within the limit, rule (a); core
            facilities included when reached.
        origins: Origins (spatial units) that reach one of those facilities within the limit,
            rule (b); core origins included when they do.
        nodes: Network nodes within the limit of a core origin or of a kept facility; every
            node of a route that counts for (a) or (b) is among them.
    """

    facilities: frozenset[F]
    origins: frozenset[O]
    nodes: frozenset[NodeId]


def _within(
    graphs: Iterable[nx.DiGraph[NodeId]], sources: Iterable[NodeId], limit_min: float
) -> set[NodeId]:
    """Nodes reachable from or towards any source within ``limit_min`` on any graph."""
    found: set[NodeId] = set()
    starts = set(sources)
    for graph in graphs:
        present = [s for s in starts if s in graph]
        if not present:
            continue
        for search in (graph, graph.reverse(copy=False)):
            found |= set(
                nx.multi_source_dijkstra_path_length(
                    search, present, cutoff=limit_min, weight="weight"
                )
            )
    return found


def travel_time_buffer[O: Hashable, F: Hashable](
    edges: Iterable[NetworkEdge],
    core_origins: Mapping[O, NodeId],
    origins: Mapping[O, NodeId],
    facilities: Mapping[F, NodeId],
    limit_min: float,
) -> TravelTimeBuffer[O, F]:
    """Select the buffer of a municipality by travel time (Spec 01 R2; OQ-28 decision 1).

    Args:
        edges: Network edges of the candidate area (times in minutes per mode and direction).
        core_origins: Origin id → network node, for the municipality's own spatial units.
        origins: Origin id → network node, for every candidate spatial unit (core ones may be
            included).
        facilities: Facility id → network node, for every candidate facility (core and
            neighbouring).
        limit_min: Time limit in minutes (the upper value of the car ``T₀``; OQ-28), > 0.

    Returns:
        The kept facilities, origins and network nodes. A facility or origin is kept when its
        node lies within the limit, by walking or by car, in either direction (rules (a) and
        (b) above).

    Raises:
        ValueError: If ``limit_min`` is not positive.
    """
    if not limit_min > 0:
        raise ValueError(f"time limit must be positive, got {limit_min!r}")
    edge_list = list(edges)
    graphs = [directed_graph(edge_list, mode) for mode in BUFFER_MODES]
    near_core = _within(graphs, core_origins.values(), limit_min)
    kept_facilities = frozenset(f for f, node in facilities.items() if node in near_core)
    near_facilities = _within(graphs, (facilities[f] for f in kept_facilities), limit_min)
    kept_origins = frozenset(o for o, node in origins.items() if node in near_facilities)
    return TravelTimeBuffer(
        facilities=kept_facilities,
        origins=kept_origins,
        nodes=frozenset(near_core | near_facilities),
    )
