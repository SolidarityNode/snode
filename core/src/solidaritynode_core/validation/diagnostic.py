"""Diagnostic model ``diagnostic-v0`` that proves the run pipeline; not a research result.

Papers 1–4 are not implemented yet. This model exists only so the platform (scenarios, runs,
background jobs, result storage, maps, comparison, export) can be tested end to end on the
synthetic demo data. Its outputs are labelled ``diagnostic`` everywhere and must never be read
as accessibility, need, vulnerability or resilience. It does three things:

1. **Overlay report** (Spec 00 §3 Scenario): applies the scenario overlay
   (:func:`~solidaritynode_core.scenarios.apply_overlay`) and reports per spatial unit what
   changed: facilities affected, capacity-input changes, closed edges. Severities are recorded,
   not applied.
2. **Shortest-path travel times** on the package network, before and after the scenario, from
   every unit centroid to every open facility, per mode, checked against the package's
   hand-check table (DP-002). This is a plain shortest path on the directed graph of the edge
   times (ADR 0024: one-way edges and a time per direction; on foot with the slope, OQ-36, one
   direction at a time and not the mean of both): no access
   weight (OQ-3), no car-access classes (OQ-5), no times per group; it is not the
   Paper 1 §5 accessibility model.
3. **Seeded noise** ``diagnostic_noise`` per ``unit × group × service``, so uncertainty display,
   totals and reproducibility (same seed, same output) can be tested. It means nothing. Draws
   are **joint** (registry contract, ADR 0008): draw ``i`` has one shared factor ``s_i`` used by
   every cell plus an independent term per cell, ``noise = (s_i + e_{cell,i}) / sqrt(2)``. Each
   cell is standard normal; any two cells have correlation 0.5, so totals across cells must be
   computed from the same sample index. All draws come from ``numpy.random.default_rng(seed)``.

Version 0.2.0: joint draws (0.1.0 drew every cell independently). Version 0.2.1: the hand-check
result also says, per mode, how many pairs were checked, and which modes could not be checked
because the package has no expected times for that mode's set of closed edges (values unchanged).
Version 0.3.0: travel times on the directed network (ADR 0024); on a network without one-way edges
or times per direction the values are the same as 0.2.1. Version 0.3.1: the hand-check also
compares the times from the facilities to the units where the package gives them (``direction``
column; ``by_direction`` counts); the results are unchanged. Version 0.3.2: a scenario may close
an edge one way only (ADR 0024); hand-check times are compared only for closures in both
directions; ``closed_directions`` in the diagnostics. Version 0.4.0: new edges and edge changes
of a scenario change the network (#79); each spatial unit lists the network changes that touch
it, and the hand-check with the scenario is skipped for the modes whose network the scenario changes
(the package's hand-checked times are for its own network); a scenario without network changes gives
the same values as 0.3.2. Version 0.5.0: walking times include the slope of each edge, uphill and
downhill (OQ-36, #93); ``walking_slope`` in the diagnostics. Without slope data the values are the
same as 0.4.0.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import networkx as nx
import numpy as np

from solidaritynode_core.accessibility.network import (
    ClosureDirection,
    TravelDirection,
    directed_graph,
    shortest_route,
    travel_times,
)
from solidaritynode_core.accessibility.slope import walking_slope_record
from solidaritynode_core.model.entities import (
    EdgeChange,
    NewEdge,
    Scenario,
    ScenarioKind,
    TransportMode,
)
from solidaritynode_core.model.ids import FacilityId, GroupId, ScenarioId, ServiceId, UnitId
from solidaritynode_core.model.messages import message
from solidaritynode_core.model.registry import (
    STATIC_TIME,
    CellSamples,
    IndicatorSpec,
    ModelResult,
    ModelSpec,
    ProgressFn,
    ResultCell,
)
from solidaritynode_core.model.study_area import NetworkEdge, NodeId, StudyArea
from solidaritynode_core.scenarios.overlay import apply_overlay, open_edges

__all__ = [
    "DIAGNOSTIC_LABEL",
    "DIAGNOSTIC_MODEL_ID",
    "DIAGNOSTIC_MODEL_VERSION",
    "DIAGNOSTIC_V0",
    "EMPTY_SCENARIO",
    "NearestRoute",
    "UnitRoutes",
    "nearest_routes",
    "run_diagnostic",
    "shortest_travel_times",
]

DIAGNOSTIC_MODEL_ID = "diagnostic-v0"
DIAGNOSTIC_MODEL_VERSION = "0.5.0"
DIAGNOSTIC_LABEL = "Diagnostic model: not a research result"
MODES: tuple[TransportMode, ...] = (TransportMode.WALK, TransportMode.CAR)
_TOLERANCE = 1e-6
_MAX_SAMPLES = 10_000

EMPTY_SCENARIO = Scenario(
    id=ScenarioId("baseline"),
    name=message("scenario.baseline_name"),
    kind=ScenarioKind.COUNTERFACTUAL,
)
"""The empty overlay: running it gives the baseline."""

INDICATORS: tuple[IndicatorSpec, ...] = (
    IndicatorSpec("diagnostic_noise", "Diagnostic noise (meaningless)", "1", False, True),
    *(
        IndicatorSpec(
            f"travel_time_{m.value}_min",
            f"Shortest {m.value} time to nearest facility offering the service (diagnostic)",
            "min",
            True,
            False,
            better="lower",
        )
        for m in MODES
    ),
    IndicatorSpec(
        "facilities_affected",
        "Facilities in the unit changed by the scenario, for this service",
        "count",
        True,
        False,
    ),
    IndicatorSpec(
        "closed_edges", "Closed network edges touching the spatial unit", "count", True, False
    ),
)


def shortest_travel_times(
    area: StudyArea,
    mode: TransportMode,
    closed_edges: frozenset[str] = frozenset(),
    closed_directions: Mapping[str, ClosureDirection] | None = None,
    direction: TravelDirection = "to_facility",
) -> dict[tuple[UnitId, FacilityId], float]:
    """Return shortest network times from every unit centroid to every facility (diagnostic).

    Dijkstra on the directed graph of ``mode`` (ADR 0024), between each unit's node and each
    facility in ``direction``, with ``closed_edges`` removed. Not the Paper 1 §5 travel time
    model (Spec 01).

    Args:
        area: Study area (core and buffer units, open facilities, network).
        mode: Transport mode whose edge times are used.
        closed_edges: Edge ids to leave out, in both directions unless
            ``closed_directions`` says otherwise.
        closed_directions: Edge id → ``inDirection`` or ``inOppositeDirection`` for edges of
            ``closed_edges`` closed one way only (INSPIRE values, ADR 0024).
        direction: ``to_facility`` (unit → facility, the client travels; the default) or
            ``from_facility`` (facility → unit, the staff travels; OQ-5).

    Returns:
        Minutes per ``(unit, facility)``; unreachable pairs are absent.
    """
    graph = _graph(area, mode, closed_edges, closed_directions)
    origins = {unit.id: area.unit_nodes[unit.id] for unit in area.units}
    facilities = {f.id: area.facility_nodes[f.id] for f in area.facilities}
    return travel_times(graph, origins, facilities, direction)


def _graph(
    area: StudyArea,
    mode: TransportMode,
    closed_edges: frozenset[str],
    closed_directions: Mapping[str, ClosureDirection] | None,
) -> nx.DiGraph[NodeId]:
    """The directed graph of ``mode`` without ``closed_edges`` (ADR 0024)."""
    directions = closed_directions or {}
    closed: dict[str, ClosureDirection] = {
        eid: directions.get(eid, "bothDirections") for eid in closed_edges
    }
    return directed_graph(area.edges, mode, closed)


@dataclass(frozen=True, slots=True)
class NearestRoute:
    """The nearest facility offering a service from one unit, and the quickest route to it.

    Attributes:
        facility_id: The nearest facility (ties: the smallest id).
        facility_name: Its name (a facility the scenario adds has the scenario's name).
        travel_time_min: Minutes, equal to the run's ``travel_time_<mode>_min`` value.
        edge_ids: Network edges of the route, in travel order (empty when the facility stands
            at the unit's own node).
    """

    facility_id: FacilityId
    facility_name: str
    travel_time_min: float
    edge_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class UnitRoutes:
    """A unit's nearest facility and route without the scenario and with it.

    ``None`` when no facility offering the service can be reached.
    """

    unit_id: UnitId
    baseline: NearestRoute | None
    scenario: NearestRoute | None


def nearest_routes(
    area: StudyArea,
    scenario: Scenario | None,
    service: ServiceId,
    mode: TransportMode,
) -> list[UnitRoutes]:
    """Return, per core unit, the nearest facility offering ``service`` and the route to it.

    Spec: ADR 0024 (shortest paths on the directed network), ADR 0025 (the route on a map);
    the same network, closures and facilities as :func:`run_diagnostic`, so the minutes equal
    the run's ``travel_time_<mode>_min`` values (``baseline`` and median). Shown on the run
    and comparison maps (#254); nothing is stored. Diagnostic, not a research result.

    Args:
        area: Study area of the run's data version.
        scenario: The run's scenario; ``None`` for the baseline.
        service: Service the facilities must offer.
        mode: Transport mode of the times and the route.

    Returns:
        One entry per core unit, sorted by unit id.
    """
    overlay = apply_overlay(area, scenario or EMPTY_SCENARIO)
    closed = overlay.closed_edges if mode in overlay.closed_modes else frozenset()
    sides = (
        (area, frozenset[str](), None),
        (overlay.area, closed, overlay.closed_directions),
    )
    found: list[dict[UnitId, NearestRoute | None]] = []
    units = sorted(area.core_units, key=lambda u: u.id)
    for side_area, side_closed, side_directions in sides:
        graph = _graph(side_area, mode, side_closed, side_directions)
        times = shortest_travel_times(side_area, mode, side_closed, side_directions)
        names = {f.id: f.name for f in side_area.facilities}
        offering = sorted(f.id for f in side_area.facilities if service in f.services)
        routes: dict[UnitId, NearestRoute | None] = {}
        for unit in units:
            reachable = [(times[(unit.id, f)], f) for f in offering if (unit.id, f) in times]
            if not reachable:
                routes[unit.id] = None
                continue
            minutes, facility = min(reachable)
            edges = shortest_route(
                graph, side_area.unit_nodes[unit.id], side_area.facility_nodes[facility]
            )
            routes[unit.id] = NearestRoute(facility, names[facility], minutes, edges or ())
        found.append(routes)
    before, after = found
    return [UnitRoutes(u.id, before[u.id], after[u.id]) for u in units]


_DIRECTIONS: tuple[TravelDirection, ...] = ("to_facility", "from_facility")


def _check(
    expected: Mapping[tuple[str, str, str, str], float],
    computed: Mapping[
        tuple[TransportMode, TravelDirection], Mapping[tuple[UnitId, FacilityId], float]
    ],
) -> dict[str, Any]:
    """Compare ``expected`` hand-check times with ``computed`` ones.

    Keys of ``expected`` are ``(mode, direction, unit, facility)``. Returns ``available``,
    ``checked``, ``passed``, ``mismatches``, ``by_mode`` (pairs checked per mode, with 0 for a
    mode the package has no expected times for, so the run page can say which modes were not
    checked) and ``by_direction`` (pairs checked per direction, ADR 0024).
    """
    mismatches = []
    for (mode, direction, unit, facility), minutes in sorted(expected.items()):
        towards: TravelDirection = (
            "from_facility" if direction == "from_facility" else "to_facility"
        )
        times = computed[(TransportMode(mode), towards)]
        got = times.get((UnitId(unit), FacilityId(facility)))
        if got is None or abs(got - minutes) > _TOLERANCE:
            mismatches.append(
                {
                    "mode": mode,
                    "direction": direction,
                    "unit": unit,
                    "facility": facility,
                    "expected": minutes,
                    "got": got,
                }
            )
    return {
        "available": bool(expected),
        "checked": len(expected),
        "passed": len(expected) - len(mismatches),
        "mismatches": mismatches,
        "by_mode": {
            mode.value: sum(1 for (m, *_) in expected if m == mode.value) for mode in MODES
        },
        "by_direction": {d: sum(1 for (_, dd, *_) in expected if dd == d) for d in _DIRECTIONS},
    }


def _closed_text(edge: NetworkEdge, direction: str | None) -> str:
    """Say in words which way an edge is closed (both, or from one node to the other)."""
    if direction is None:
        return message("change.edge_closed", edge=edge.id)
    start, end = (edge.from_node, edge.to_node)
    if direction == "inOppositeDirection":
        start, end = end, start
    return message("change.edge_closed_one_way", edge=edge.id, start=start, end=end)


def _nearest(
    times: Mapping[tuple[UnitId, FacilityId], float],
    unit: UnitId,
    facilities: list[FacilityId],
) -> float | None:
    values = [times[(unit, f)] for f in facilities if (unit, f) in times]
    return min(values) if values else None


def run_diagnostic(
    area: StudyArea,
    scenario: Scenario | None,
    config: Mapping[str, Any],
    seed: int,
    progress: ProgressFn,
) -> ModelResult:
    """Run ``diagnostic-v0`` (see the module docstring); not a research result.

    Args:
        area: Study area of one data package version.
        scenario: Overlay to apply; ``None`` runs the baseline.
        config: ``n_samples`` (int, 1–10000, default 200) draws of ``diagnostic_noise``.
        seed: Seed of ``numpy.random.default_rng``; same seed, same output.
        progress: Called with the completed fraction; may raise to cancel.

    Returns:
        Cells for core units only (OQ-28): ``diagnostic_noise`` (5th–95th percentile interval),
        nearest-facility travel time per mode before (``baseline``) and after the scenario,
        ``facilities_affected`` and ``closed_edges``. Tables ``travel_times`` and
        ``unit_changes``; diagnostics with the hand-check result and :data:`DIAGNOSTIC_LABEL`.
    """
    n_samples = int(config.get("n_samples", 200))
    if not 1 <= n_samples <= _MAX_SAMPLES:
        raise ValueError(f"n_samples must be in [1, {_MAX_SAMPLES}]")
    scenario = scenario or EMPTY_SCENARIO
    progress(0.0)
    overlay = apply_overlay(area, scenario)
    after_area = overlay.area
    progress(0.1)

    # Towards the facilities (the client travels): the results. From the facilities: only to
    # compare with the hand-check table (ADR 0024).
    times_before: dict[
        tuple[TransportMode, TravelDirection], dict[tuple[UnitId, FacilityId], float]
    ]
    times_before, times_after = {}, {}
    closed_by_mode: dict[TransportMode, frozenset[str]] = {}
    for k, mode in enumerate(MODES):
        closed = overlay.closed_edges if mode in overlay.closed_modes else frozenset()
        closed_by_mode[mode] = closed
        for direction in _DIRECTIONS:
            times_before[(mode, direction)] = shortest_travel_times(area, mode, direction=direction)
            times_after[(mode, direction)] = shortest_travel_times(
                after_area, mode, closed, overlay.closed_directions, direction=direction
            )
        progress(0.1 + 0.4 * (k + 1) / len(MODES))
    before = {mode: times_before[(mode, "to_facility")] for mode in MODES}
    after = {mode: times_after[(mode, "to_facility")] for mode in MODES}

    changed_modes: set[TransportMode] = set()
    for intervention in scenario.interventions:
        if isinstance(intervention, NewEdge):
            changed_modes |= set(intervention.travel_time_min)
        elif isinstance(intervention, EdgeChange):
            changed_modes.add(intervention.mode)
    expected_before: dict[tuple[str, str, str, str], float] = {}
    expected_after: dict[tuple[str, str, str, str], float] = {}
    for check in area.hand_checks:
        key = (check.mode.value, check.direction, check.unit, check.facility)
        if not check.closed_edges:
            expected_before[key] = check.travel_time_min
        # The hand-check table has closures in both directions only (DP-002).
        one_way = bool(closed_by_mode[check.mode] & set(overlay.closed_directions))
        # Hand-checked times are for the package's network: none for a mode the scenario's
        # new edges or edge changes touch (#79).
        same_network = check.mode not in changed_modes
        if check.closed_edges == closed_by_mode[check.mode] and not one_way and same_network:
            expected_after[key] = check.travel_time_min
    diagnostics: dict[str, Any] = {
        "label": DIAGNOSTIC_LABEL,
        "hand_check": {
            "baseline": _check(expected_before, times_before),
            "scenario": _check(expected_after, times_after),
        },
        "closed_edges": sorted(overlay.closed_edges),
        "closed_directions": dict(sorted(overlay.closed_directions.items())),
        "closed_modes": sorted(m.value for m in overlay.closed_modes),
        "walking_slope": walking_slope_record(open_edges(overlay)),
    }
    if overlay.recorded:
        # Placeholders without behaviour (ADR 0016): listed so the run shows they were not
        # applied. Only present when the scenario has some, so other outputs are unchanged.
        diagnostics["recorded_only"] = list(overlay.recorded)
    progress(0.6)

    travel_rows: list[dict[str, Any]] = []
    for mode in MODES:
        for unit in area.units:
            for facility in after_area.facilities:
                pair = (unit.id, facility.id)
                check_key = (mode.value, "to_facility", str(unit.id), str(facility.id))
                travel_rows.append(
                    {
                        "unit_id": unit.id,
                        "facility_id": facility.id,
                        "mode": mode.value,
                        "before_min": before[mode].get(pair),
                        "after_min": after[mode].get(pair),
                        "expected_before_min": expected_before.get(check_key),
                        "expected_after_min": expected_after.get(check_key),
                    }
                )

    edges = {e.id: e for e in after_area.edges}  # with the scenario's new edges (#79)
    closed_touching: dict[UnitId, list[str]] = {}
    for eid in sorted(overlay.closed_edges):
        edge = edges[eid]
        for unit_id in {area.node_units[edge.from_node], area.node_units[edge.to_node]}:
            closed_touching.setdefault(unit_id, []).append(eid)
    network_touching: dict[UnitId, list[str]] = {}
    for record in overlay.network:
        edge = edges[record.edge]
        for unit_id in sorted({area.node_units[edge.from_node], area.node_units[edge.to_node]}):
            network_touching.setdefault(unit_id, []).append(record.detail)
    unit_rows = []
    for unit in area.units:
        changes = [c for c in overlay.changes if c.unit == unit.id]
        unit_rows.append(
            {
                "unit_id": unit.id,
                "role": area.unit_roles[unit.id],
                "facilities_affected": len({c.facility for c in changes}),
                "capacity_changes": sum(1 for c in changes if c.kind == "capacity"),
                "closed_edges": len(closed_touching.get(unit.id, [])),
                "details": [
                    message("change.facility", facility=c.facility, detail=c.detail)
                    for c in changes
                ]
                + network_touching.get(unit.id, [])
                + [
                    _closed_text(edges[e], overlay.closed_directions.get(e))
                    for e in closed_touching.get(unit.id, [])
                ],
            }
        )
    progress(0.7)

    rng = np.random.default_rng(seed)
    # One joint Monte Carlo draw per sample index: the shared factor first, then the independent
    # terms of every cell in a fixed order (units, groups, services sorted by id).
    shared = rng.standard_normal(n_samples)
    cells: list[ResultCell] = []
    samples: list[CellSamples] = []
    offering_before = {
        s.id: [f.id for f in area.facilities if s.id in f.services] for s in area.services
    }
    offering_after = {
        s.id: [f.id for f in after_area.facilities if s.id in f.services] for s in area.services
    }
    units = sorted(area.core_units, key=lambda u: u.id)
    groups = sorted(area.groups, key=lambda g: g.id)
    services = sorted(area.services, key=lambda s: s.id)
    for unit in units:
        for group in groups:
            for service in services:
                cells.extend(
                    _cells(
                        unit.id,
                        group.id,
                        service.id,
                        before,
                        after,
                        offering_before[service.id],
                        offering_after[service.id],
                        len(
                            {
                                c.facility
                                for c in overlay.changes
                                if c.unit == unit.id and service.id in c.services
                            }
                        ),
                        len(closed_touching.get(unit.id, [])),
                    )
                )
                draws = (shared + rng.standard_normal(n_samples)) / np.sqrt(2.0)
                samples.append(
                    CellSamples(
                        unit.id, group.id, service.id, STATIC_TIME, "diagnostic_noise", draws
                    )
                )
                low, high = np.quantile(draws, [0.05, 0.95])
                cells.append(
                    ResultCell(
                        unit.id,
                        group.id,
                        service.id,
                        STATIC_TIME,
                        "diagnostic_noise",
                        float(draws.mean()),
                        float(low),
                        float(high),
                    )
                )
    progress(1.0)
    return ModelResult(
        model_id=DIAGNOSTIC_MODEL_ID,
        model_version=DIAGNOSTIC_MODEL_VERSION,
        indicators=INDICATORS,
        cells=tuple(cells),
        samples=tuple(samples),
        tables={"travel_times": tuple(travel_rows), "unit_changes": tuple(unit_rows)},
        diagnostics=diagnostics,
    )


def _cells(
    unit: UnitId,
    group: GroupId,
    service: ServiceId,
    before: Mapping[TransportMode, Mapping[tuple[UnitId, FacilityId], float]],
    after: Mapping[TransportMode, Mapping[tuple[UnitId, FacilityId], float]],
    offering_before: list[FacilityId],
    offering_after: list[FacilityId],
    facilities_affected: int,
    closed_edges: int,
) -> list[ResultCell]:
    out = []
    for mode in MODES:
        value = _nearest(after[mode], unit, offering_after)
        base = _nearest(before[mode], unit, offering_before)
        out.append(
            ResultCell(
                unit,
                group,
                service,
                STATIC_TIME,
                f"travel_time_{mode.value}_min",
                value,
                value,
                value,
                base,
            )
        )
    for indicator, count in (
        ("facilities_affected", facilities_affected),
        ("closed_edges", closed_edges),
    ):
        value = float(count)
        out.append(ResultCell(unit, group, service, STATIC_TIME, indicator, value, value, value))
    return out


def _run(
    area: StudyArea,
    scenario: object,
    config: Mapping[str, Any],
    seed: int,
    progress: ProgressFn,
) -> ModelResult:
    if scenario is not None and not isinstance(scenario, Scenario):
        raise TypeError("diagnostic-v0 expects a core Scenario or None")
    return run_diagnostic(area, scenario, config, seed, progress)


DIAGNOSTIC_V0 = ModelSpec(
    id=DIAGNOSTIC_MODEL_ID,
    version=DIAGNOSTIC_MODEL_VERSION,
    description=DIAGNOSTIC_LABEL,
    diagnostic=True,
    default_config={"n_samples": 200},
    run=_run,
    indicators=INDICATORS,
)
"""Registry entry of the diagnostic model."""
