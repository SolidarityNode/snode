"""Study-area buffer by travel time: known answers on the demo (Spec 01 R2; OQ-28 decision 1)."""

from __future__ import annotations

import pytest

from solidaritynode_core.accessibility import travel_time_buffer
from solidaritynode_core.model import TransportMode
from solidaritynode_core.model.study_area import NetworkEdge
from tests.fixtures import packages

WALK, CAR = TransportMode.WALK, TransportMode.CAR


# Demo package 1.1.0 (F3 closed), car minutes: A3 -E03 3- F4 -E04 1- B1; A6 -E10 1.8- F2;
# A2 -E07 1- F1 -E08 3- A5; A1 -E01 4- A2; B2 -E06 4- A6; A4 -E13 10- A5. By hand:
# limit 2: A2 reaches F1 (1), A6 reaches F2 (1.8); F4 (3 from A3) is out.
# limit 3: F4 joins (A3), so B1 (1 from F4) competes; A5 reaches F1 in 3; B2 is 5.8 from F2.
# limit 6: B2 (4 + 1.8) and A1 (4 + 1 to F1) join; A4 is 10 from A5, out.
# limit 45 (the demo's upper car T0): everything, as in the package (B1, B2 and F4 stay in).
@pytest.mark.parametrize(
    ("limit", "facilities", "origins"),
    [
        (2, {"F1", "F2"}, {"A2", "A6"}),
        (3, {"F1", "F2", "F4"}, {"A2", "A3", "A5", "A6", "B1"}),
        (6, {"F1", "F2", "F4"}, {"A1", "A2", "A3", "A5", "A6", "B1", "B2"}),
        (45, {"F1", "F2", "F4"}, {"A1", "A2", "A3", "A4", "A5", "A6", "B1", "B2"}),
    ],
)
def test_demo_buffer_known_answers(limit: float, facilities: set[str], origins: set[str]) -> None:
    area = packages.load("1.1.0")
    core = {u: n for u, n in area.unit_nodes.items() if area.unit_roles[u] == "core"}
    buffer = travel_time_buffer(area.edges, core, area.unit_nodes, area.facility_nodes, limit)
    assert set(buffer.facilities) == facilities
    assert set(buffer.origins) == origins


def test_route_nodes_are_kept() -> None:
    # Core unit U reaches facility F only through M, a node of no unit; X lies beyond F.
    edges = (
        NetworkEdge("E1", "U", "M", {CAR: 2}),
        NetworkEdge("E2", "M", "F", {CAR: 2}),
        NetworkEdge("E3", "F", "X", {CAR: 20}),
    )
    buffer = travel_time_buffer(edges, {"u": "U"}, {"u": "U", "x": "X"}, {"f": "F"}, 10)
    assert buffer.facilities == {"f"}
    assert buffer.origins == {"u"}
    assert buffer.nodes == {"U", "M", "F"}


def test_either_direction_and_walking_count() -> None:
    # One-way for cars, F → U only, 5 min; on foot only a path of 8 min U → G.
    edges = (
        NetworkEdge("E1", "U", "F", {CAR: 5}, reverse_travel_time_min={CAR: None}),
        NetworkEdge("E2", "U", "G", {WALK: 8}),
    )
    buffer = travel_time_buffer(edges, {"u": "U"}, {"u": "U"}, {"f": "F", "g": "G"}, 10)
    assert buffer.facilities == {"f", "g"}


def test_limit_must_be_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        travel_time_buffer((), {}, {}, {}, 0)
