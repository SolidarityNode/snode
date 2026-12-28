"""Closing an edge in one direction only (ADR 0024; #169), on the demo data (DP-001)."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from solidaritynode_core.model import (
    FacilityId,
    NetworkDisruption,
    Rationing,
    Scenario,
    ScenarioId,
    ScenarioKind,
    TransportMode,
    UnitId,
)
from solidaritynode_core.scenarios import check_references
from solidaritynode_core.validation import run_diagnostic
from solidaritynode_core.validation.diagnostic import shortest_travel_times
from tests.fixtures import packages

WALK, CAR = TransportMode.WALK, TransportMode.CAR


def _close(edge: str, direction: str | None, modes: frozenset[TransportMode]) -> Scenario:
    directions: Any = {edge: direction} if direction else {}
    return Scenario(
        id=ScenarioId("one-way"),
        name="one-way closure",
        kind=ScenarioKind.DISRUPTION,
        network_disruption=NetworkDisruption(modes, frozenset({edge}), directions=directions),
        rationing=Rationing.UNIFORM,
    )


def _noop(_: float) -> None:
    return None


def test_a_direction_for_an_edge_that_is_not_closed_is_refused() -> None:
    with pytest.raises(ValueError, match="direction given for links that are not closed: E05"):
        NetworkDisruption(frozenset({WALK}), frozenset({"E02"}), directions={"E05": "inDirection"})


def test_closing_e02_from_a2_to_a3_changes_only_trips_that_way() -> None:
    """E02 is drawn N-A2 → N-A3. Closed that way only: A1 → F2 goes round (as with E02 closed
    both ways), A3 → F1 still uses E02 from A3 to A2 (as in the baseline)."""
    area = packages.load("1.0.0")
    expected = {
        (h.closed_edges, h.unit, h.facility): h.travel_time_min
        for h in area.hand_checks
        if h.mode is WALK and h.direction == "to_facility"
    }
    one_way = shortest_travel_times(area, WALK, frozenset({"E02"}), {"E02": "inDirection"})
    both = frozenset({"E02"})
    a1_f2 = (UnitId("A1"), FacilityId("F2"))
    a3_f1 = (UnitId("A3"), FacilityId("F1"))
    assert one_way[a1_f2] == pytest.approx(expected[(both, *a1_f2)])
    assert one_way[a1_f2] > expected[(frozenset(), *a1_f2)]
    assert one_way[a3_f1] == pytest.approx(expected[(frozenset(), *a3_f1)])
    assert one_way[a3_f1] < expected[(both, *a3_f1)]


def test_the_run_says_which_way_and_compares_no_hand_check_for_a_one_way_closure() -> None:
    area = packages.load("1.0.0")
    result = run_diagnostic(
        area, _close("E02", "inDirection", frozenset({WALK, CAR})), {"n_samples": 10}, 1, _noop
    )
    assert result.diagnostics["closed_directions"] == {"E02": "inDirection"}
    check = result.diagnostics["hand_check"]["scenario"]
    assert check["checked"] == 0  # the package has hand-check times for closures both ways only
    assert result.diagnostics["hand_check"]["baseline"]["mismatches"] == []
    changes = {row["unit_id"]: row["details"] for row in result.tables["unit_changes"]}
    assert "edge E02 closed from N-A2 to N-A3" in changes["A2"]
    both = run_diagnostic(
        area, _close("E02", None, frozenset({WALK, CAR})), {"n_samples": 10}, 1, _noop
    )
    assert (
        "edge E02 closed"
        in {row["unit_id"]: row["details"] for row in both.tables["unit_changes"]}["A2"]
    )


def test_closing_a_direction_the_data_does_not_allow_needs_attention() -> None:
    """A new data version made E02 one-way for cars (only N-A2 → N-A3): a scenario that closes
    N-A3 → N-A2 by car closes nothing, and needs attention."""
    area = packages.load("1.0.0")
    edges = tuple(
        dataclasses.replace(e, reverse_travel_time_min={CAR: None}) if e.id == "E02" else e
        for e in area.edges
    )
    newer = dataclasses.replace(area, edges=edges, package_version="1.2.0")
    closing = _close("E02", "inOppositeDirection", frozenset({CAR, WALK}))
    assert check_references(area, closing) == []
    assert check_references(newer, closing) == [
        "edge E02: in data 1.2.0 it cannot be travelled from N-A3 to N-A2 by car, so there is "
        "nothing to close that way"
    ]
    assert check_references(newer, _close("E02", "inDirection", frozenset({CAR}))) == []
