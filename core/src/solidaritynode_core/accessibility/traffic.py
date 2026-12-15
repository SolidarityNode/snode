"""Traffic and parking in car travel times (Spec 01 R11; OQ-53, OQ-54).

Traffic is a factor on the car time of each network edge, by the zone type the edge lies in
(urban, peri-urban, rural; the ``zones`` layer of a package). It is applied to every edge
**before** the shortest path, so the quickest route may change with the traffic. Parking is a
number of minutes added once per car trip, by the zone type of the destination: the facility
for a client trip, the unit for a staff trip. Both are uncertain parameters, drawn in the
Monte Carlo (one factor for the whole day, the same for residents and staff).

Without a zone layer every edge and place has the zone type ``None``, and the row for the whole
study area applies. Without a value, the factor is 1 and parking 0 minutes (OQ-53 point 4).
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from typing import Any

import networkx as nx
import numpy as np
import numpy.typing as npt

from solidaritynode_core.accessibility.network import TravelDirection, directed_graph
from solidaritynode_core.model.entities import TransportMode
from solidaritynode_core.model.study_area import NetworkEdge, NodeId

__all__ = ["car_travel_times"]


def car_travel_times[O: Hashable, F: Hashable](
    edges: Iterable[NetworkEdge],
    origins: Mapping[O, NodeId],
    facilities: Mapping[F, NodeId],
    direction: TravelDirection,
    traffic: Mapping[str | None, npt.NDArray[np.float64]],
) -> npt.NDArray[np.float64]:
    """Car travel times with traffic, one value per draw (Spec 01 R11; OQ-53).

    The car time of each edge is multiplied by the traffic factor of its zone type in that draw,
    and the shortest path is found on those times. When every edge has the same factor (one
    value for the whole area, or none) the quickest route does not change, so the network times
    are scaled; otherwise one search is made per draw.

    Args:
        edges: Network edges, with their ``zone_type`` (``None`` without a zone layer).
        origins: Origin id (a spatial unit) → its network node, in output order.
        facilities: Facility id → its network node, in output order.
        direction: ``to_facility`` (the client travels) or ``from_facility`` (the staff).
        traffic: Zone type → factor draws ``(n,)``, for every zone type of the edges (``None``
            for edges without one). All arrays have the same length ``n``.

    Returns:
        Minutes with shape ``(origins, facilities, n)``, without parking; ``inf`` where the
        facility cannot be reached by car.

    Raises:
        ValueError: If a zone type of an edge has no factor, or the draw counts differ.

    Spec: Spec 01 R11, R13, §4.3; OQ-53, OQ-54.
    """
    edge_list = list(edges)
    sizes = {len(v) for v in traffic.values()}
    if len(sizes) != 1:
        raise ValueError(f"traffic factors need one draw count, got {sorted(sizes)}")
    n = sizes.pop()
    zone_of = {e.id: e.zone_type for e in edge_list}
    if missing := {z for z in zone_of.values() if z not in traffic}:
        raise ValueError(f"no traffic factor for zone types {sorted(map(str, missing))}")
    graph = directed_graph(edge_list, TransportMode.CAR)
    search = graph.reverse(copy=False) if direction == "to_facility" else graph
    origin_keys: Sequence[O] = list(origins)
    facility_keys: Sequence[F] = list(facilities)
    out = np.full((len(origin_keys), len(facility_keys), n), np.inf)

    used = {zone_of[str(d["edge_id"])] for _, _, d in graph.edges(data=True)}
    factors = [traffic[z] for z in used]
    uniform = all(np.array_equal(factors[0], f) for f in factors[1:]) if factors else True

    def fill(
        weight: str | Callable[[NodeId, NodeId, dict[str, Any]], float],
        k: slice | int,
        scale: npt.NDArray[np.float64] | float,
    ) -> None:
        for b, facility in enumerate(facility_keys):
            node = facilities[facility]
            if node not in search:
                continue
            reached = nx.single_source_dijkstra_path_length(search, node, weight=weight)
            for a, origin in enumerate(origin_keys):
                start = origins[origin]
                if start in reached:
                    out[a, b, k] = float(reached[start]) * scale

    if uniform:
        fill("weight", slice(None), factors[0] if factors else np.ones(n))
        return out
    for k in range(n):
        per_zone = {z: float(traffic[z][k]) for z in used}

        def weight(
            _a: NodeId, _b: NodeId, d: dict[str, Any], f: dict[str | None, float] = per_zone
        ) -> float:
            return float(d["weight"]) * f[zone_of[str(d["edge_id"])]]

        fill(weight, k, 1.0)
    return out
