"""Apply a scenario overlay to the baseline study area (Spec 00 §3 Scenario; Paper 1 §13).

A scenario is a set of **changes relative to the baseline**, never a copy of the data. This
module applies only the mechanical part of the overlay:

* capacity changes change the named capacity **input** of a facility (absolute, or percent of
  the baseline input value): places, staff, staff hours per week, hours open per week or
  throughput. A change of staff (persons) also changes the staff hours in proportion, with the
  facility's own hours per person (#78; KA-5: 4 × 30 hours, "Staff +1" gives 150). How inputs
  become capacity in service units is Paper 1 §7 (``capacity``, used by the Paper 1 model);
* new facilities are added to the study area at an existing network node;
* network changes (Paper 1 §13, §15.7; Spec 01 R28; #79) change the network the travel times are
  computed on: a new edge is added between two existing nodes, with the same time both ways; an
  edge change changes the time of one edge for one mode in both directions, as minutes
  (absolute) or percent (relative) of the time, or as km/h (absolute, needs the edge's length)
  or percent of the speed. A direction the edge cannot be travelled stays closed;
* population changes are checked and **recorded only**: they are placeholders without
  behaviour (OQ-48, #80);
* closed network edges are returned so a caller can remove them per mode;
* disruption severities ``DS_{f,c}`` are **recorded only**. How a severity changes functional
  capacity is a Paper 3 method (§7–10) and is not applied here.

**Order of application** (ADR 0016; OQ-30, a proposed default that touches the method and must
be confirmed when the Paper 3 spec is written): first the interventions, in the order new
facilities, capacity changes, network changes (new edges, then edge changes, so that a change
may refer to a new edge of the same scenario; the two kinds touch different edges otherwise),
population changes; then the disruptions, severities and closed edges, which may also hit the new
facilities and new edges of the same scenario.

It also checks references: every facility, service and edge a scenario names must exist in the
study area (stable ids, ADR 0013/0016). A reference to a closed or missing feature is reported,
never silently dropped.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from solidaritynode_core.model.entities import (
    CapacityChange,
    CapacityChangeMode,
    CapacityInputs,
    ChangeMode,
    EdgeChange,
    EdgeQuantity,
    Facility,
    NetworkDisruption,
    NewEdge,
    NewFacility,
    PopulationChange,
    Scenario,
    TransportMode,
)
from solidaritynode_core.model.ids import FacilityId, ServiceId, UnitId
from solidaritynode_core.model.messages import message
from solidaritynode_core.model.study_area import NetworkEdge, StudyArea

__all__ = [
    "EdgeRecord",
    "FacilityChange",
    "OverlayResult",
    "ScenarioReferenceError",
    "apply_overlay",
    "check_references",
    "open_edges",
    "slower_roads",
]


class ScenarioReferenceError(ValueError):
    """The scenario names features that are not in the study area, or cannot be applied."""

    def __init__(self, problems: list[str]) -> None:
        """Keep the list of problems."""
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True, slots=True)
class FacilityChange:
    """One change the overlay made to one facility.

    Attributes:
        facility: Facility id.
        unit: Spatial unit containing the facility.
        kind: ``capacity``, ``new`` or ``severity``.
        detail: Human-readable description, for example ``"S-HC staff 4 -> 5"``.
        services: Services the change concerns.
    """

    facility: FacilityId
    unit: UnitId | None
    kind: str
    detail: str
    services: frozenset[str]


@dataclass(frozen=True, slots=True)
class EdgeRecord:
    """One network change the overlay applied (#79).

    Attributes:
        edge: Edge id (an existing edge, or a new edge of the scenario).
        detail: Human-readable description, for example ``"edge E13 walk: 60 -> 30 min"``.
    """

    edge: str
    detail: str


@dataclass(frozen=True, slots=True)
class OverlayResult:
    """The baseline with the overlay applied.

    Attributes:
        area: Study area after capacity changes, new facilities and network changes.
        changes: Every facility change, in scenario order.
        closed_edges: Edges closed by the scenario.
        closed_modes: Modes for which those edges are closed.
        closed_directions: Edges of ``closed_edges`` closed one way only (``inDirection`` or
            ``inOppositeDirection``, ADR 0024); the others are closed both ways.
        recorded: Interventions recorded but not applied (population changes), as
            human-readable lines in application order.
        network: Network changes applied, in application order, followed by a line for each
            new edge the scenario also closes (added, then closed: no net effect, OQ-30).
    """

    area: StudyArea
    changes: tuple[FacilityChange, ...]
    closed_edges: frozenset[str]
    closed_modes: frozenset[TransportMode]
    recorded: tuple[str, ...] = ()
    network: tuple[EdgeRecord, ...] = ()
    closed_directions: Mapping[str, Literal["inDirection", "inOppositeDirection"]] = field(
        default_factory=dict
    )


def check_references(area: StudyArea, scenario: Scenario) -> list[str]:
    """Return every reference problem of ``scenario`` against ``area`` (Spec 00 §3).

    Args:
        area: Study area of one data package version (open facilities only).
        scenario: The scenario overlay.

    Returns:
        Human-readable problems; empty when every reference resolves.
    """
    facilities = {f.id: f for f in area.facilities}
    nodes = set(area.node_units)
    edges = {e.id: e for e in area.edges}
    problems: list[str] = []
    new_ids: set[str] = set()
    for intervention in scenario.interventions:
        if isinstance(intervention, NewFacility):
            fid = intervention.facility.id
            if fid in facilities or fid in new_ids:
                problems.append(message("scenario.new_facility_exists", facility=fid))
            if intervention.node_id is None or intervention.node_id not in nodes:
                problems.append(
                    message(
                        "scenario.new_facility_node_missing",
                        facility=fid,
                        node=intervention.node_id,
                    )
                )
            new_ids.add(fid)
    for intervention in scenario.interventions:
        if isinstance(intervention, CapacityChange):
            problems.extend(_capacity_problems(facilities, intervention))
    new_edges: dict[str, NewEdge] = {}
    for intervention in scenario.interventions:
        if isinstance(intervention, NewEdge):
            if intervention.id in edges or intervention.id in new_edges:
                problems.append(message("scenario.new_edge_exists", edge=intervention.id))
            for node in (intervention.from_node, intervention.to_node):
                if node not in nodes:
                    problems.append(
                        message("scenario.new_edge_node_missing", edge=intervention.id, node=node)
                    )
            new_edges[intervention.id] = intervention
    problems.extend(_network(area, scenario)[2])
    for intervention in scenario.interventions:
        if isinstance(intervention, PopulationChange):
            problems.extend(_population_problems(area, intervention))
    # Disruptions come after the interventions, so they may hit new facilities and new edges.
    for fid in scenario.facility_severities:
        if fid not in facilities and fid not in new_ids:
            problems.append(
                message("scenario.facility_missing_in", facility=fid, version=area.package_version)
            )
    if scenario.network_disruption is not None:
        for eid in sorted(scenario.network_disruption.affected_link_ids):
            closable = (
                edges[eid].closable
                if eid in edges
                else new_edges[eid].closable
                if eid in new_edges
                else None
            )
            if closable is None:
                problems.append(
                    message("scenario.edge_missing_in", edge=eid, version=area.package_version)
                )
            elif not closable:
                problems.append(message("scenario.edge_not_closable", edge=eid))
        problems.extend(_one_way_problems(edges, scenario.network_disruption, area.package_version))
    return problems


def _one_way_problems(
    edges: dict[str, NetworkEdge], disruption: NetworkDisruption, version: str
) -> list[str]:
    """A one-way closure of a direction the data does not allow for a mode (ADR 0024).

    Also how a scenario learns that a new data version made the edge one-way the other way.
    """
    problems = []
    for eid, direction in sorted(disruption.directions.items()):
        edge = edges.get(eid)
        if edge is None:
            continue  # a new edge of the scenario, or reported as missing above
        forward = direction == "inDirection"
        start, end = (edge.from_node, edge.to_node) if forward else (edge.to_node, edge.from_node)
        for mode in sorted(disruption.modes, key=lambda m: m.value):
            if edge.minutes(mode, forward=forward) is None:
                problems.append(
                    message(
                        "scenario.edge_direction_not_passable",
                        edge=eid,
                        mode=mode.value,
                        start=start,
                        end=end,
                        version=version,
                    )
                )
    return problems


def _edge(area: StudyArea, change: NewEdge) -> NetworkEdge:
    """A new edge of the scenario, the same time both ways (ADR 0016).

    Its walking time is for flat ground, and its slope comes from the elevation of its two nodes;
    when one is unknown the edge is flat (OQ-36, 2026-12-26; Spec 01 R13).
    """
    return NetworkEdge(
        change.id,
        change.from_node,
        change.to_node,
        dict(change.travel_time_min),
        change.closable,
        slope_pct=area.slope_between(change.from_node, change.to_node),
    )


def _changed_minutes(edge: NetworkEdge, change: EdgeChange, minutes: float) -> float | None:
    """The new time of one direction, or ``None`` if it cannot be computed (no length)."""
    relative = change.change is ChangeMode.RELATIVE
    if change.quantity is EdgeQuantity.TRAVEL_TIME:
        return minutes * (1 + change.amount / 100) if relative else minutes + change.amount
    if minutes == 0:
        return 0.0  # an edge crossed in no time stays so
    if relative:
        return minutes / (1 + change.amount / 100)
    if edge.length_m is None:
        return None
    km = edge.length_m / 1000
    speed = km / (minutes / 60) + change.amount
    return 60 * km / speed if speed > 0 else -1.0


def _minutes_text(value: float) -> str:
    return f"{round(value, 2):g}"


def _apply_change(edge: NetworkEdge, change: EdgeChange) -> tuple[NetworkEdge, str | None, str]:
    """Apply one edge change to both directions (ADR 0016; #79).

    A direction that follows the forward time (no time of its own) changes with it; a direction
    the edge cannot be travelled by the mode stays closed.

    Returns:
        The changed edge, a problem (``None`` when the change applies) and its description.
    """
    mode = change.mode
    there = dict(edge.travel_time_min)
    back = dict(edge.reverse_travel_time_min) if edge.reverse_travel_time_min else None
    olds: list[float] = []
    news: list[float] = []
    targets: list[dict[TransportMode, float] | dict[TransportMode, float | None]] = []
    if (forward := there.get(mode)) is not None:
        targets.append(there)
        olds.append(forward)
    if back is not None and (reverse := back.get(mode)) is not None:
        targets.append(back)
        olds.append(reverse)
    if not olds:
        return edge, message("scenario.edge_mode_missing", edge=edge.id, mode=mode), ""
    for target, old in zip(targets, olds, strict=True):
        new = _changed_minutes(edge, change, old)
        if new is None:
            return edge, message("scenario.edge_length_missing", edge=edge.id), ""
        if new <= 0 < old:
            code = (
                "scenario.edge_time_not_positive"
                if change.quantity is EdgeQuantity.TRAVEL_TIME
                else "scenario.edge_speed_not_positive"
            )
            return edge, message(code, edge=edge.id, mode=mode), ""
        target[mode] = new
        news.append(new)
    if len(set(olds)) == 1 and len(set(news)) == 1:  # the same time both ways: say it once
        olds, news = olds[:1], news[:1]
    detail = message(
        "change.edge_time",
        edge=edge.id,
        mode=mode,
        before_min=" / ".join(_minutes_text(v) for v in olds),
        after_min=" / ".join(_minutes_text(v) for v in news),
    )
    changed = dataclasses.replace(edge, travel_time_min=there, reverse_travel_time_min=back)
    return changed, None, detail


def _network(
    area: StudyArea, scenario: Scenario
) -> tuple[tuple[NetworkEdge, ...], list[EdgeRecord], list[str]]:
    """The network after the scenario's new edges and edge changes, in that order (#79).

    Returns the edges, a record per applied change, and the problems; an edge change that
    refers to a missing edge or cannot be applied is a problem and changes nothing.
    """
    edges: dict[str, NetworkEdge] = {e.id: e for e in area.edges}
    records: list[EdgeRecord] = []
    problems: list[str] = []
    nodes = set(area.node_units)
    for intervention in scenario.interventions:
        if (
            isinstance(intervention, NewEdge)
            and intervention.id not in edges
            and {intervention.from_node, intervention.to_node} <= nodes
        ):
            edges[intervention.id] = _edge(area, intervention)
            times = ", ".join(
                message("change.travel_time", mode=m, minutes=t)
                for m, t in sorted(intervention.travel_time_min.items())
            )
            records.append(
                EdgeRecord(
                    intervention.id,
                    message(
                        "change.edge_added",
                        edge=intervention.id,
                        nodes=f"{intervention.from_node}-{intervention.to_node}",
                        times=times,
                    ),
                )
            )
    for intervention in scenario.interventions:
        if not isinstance(intervention, EdgeChange):
            continue
        edge = edges.get(intervention.edge)
        if edge is None:
            problems.append(
                message(
                    "scenario.edge_missing_in",
                    edge=intervention.edge,
                    version=area.package_version,
                )
            )
            continue
        changed, problem, detail = _apply_change(edge, intervention)
        if problem:
            problems.append(problem)
            continue
        edges[edge.id] = changed
        records.append(EdgeRecord(edge.id, detail))
    return tuple(edges.values()), records, problems


def _population_problems(area: StudyArea, change: PopulationChange) -> list[str]:
    units = {u.id: u for u in area.units}
    unit = units.get(change.unit)
    if unit is None:
        return [message("scenario.unit_missing_in", unit=change.unit, version=area.package_version)]
    if change.group not in {g.id for g in area.groups}:
        return [
            message("scenario.group_missing_in", group=change.group, version=area.package_version)
        ]
    current = unit.population_by_group.get(change.group, 0.0)
    after = (
        current * (1.0 + change.amount / 100.0)
        if change.change is ChangeMode.RELATIVE
        else current + change.amount
    )
    if after < 0:
        return [message("scenario.population_negative", unit=change.unit, group=change.group)]
    return []


def _recorded(intervention: PopulationChange) -> str:
    return message(
        "recorded.population_relative"
        if intervention.change is ChangeMode.RELATIVE
        else "recorded.population_absolute",
        unit=intervention.unit,
        group=intervention.group,
        amount=f"{intervention.amount:+g}",
    )


def _capacity_problems(facilities: dict[FacilityId, Facility], change: CapacityChange) -> list[str]:
    facility = facilities.get(change.facility)
    if facility is None:
        return [message("scenario.facility_missing", facility=change.facility)]
    inputs = facility.capacity.get(change.service)
    if inputs is None:
        return [
            message(
                "scenario.service_not_offered", facility=change.facility, service=change.service
            )
        ]
    current = getattr(inputs, change.capacity_input)
    if current is None:
        return [
            message(
                "scenario.input_not_set",
                facility=change.facility,
                capacity_input=change.capacity_input,
            )
        ]
    if _changed(current, change) < 0:
        return [
            message(
                "scenario.input_negative",
                facility=change.facility,
                capacity_input=change.capacity_input,
            )
        ]
    if change.capacity_input == "staff" and inputs.staff_hours is not None and current == 0:
        # Staff hours follow the staff in proportion (#78): with no staff there is no ratio.
        return [message("scenario.staff_zero", facility=change.facility)]
    return []


def _changed(current: float, change: CapacityChange) -> float:
    if change.mode is CapacityChangeMode.RELATIVE:
        return current * (1.0 + change.amount / 100.0)
    return current + change.amount


def apply_overlay(area: StudyArea, scenario: Scenario) -> OverlayResult:
    """Apply ``scenario`` to ``area`` (Spec 00 §3 Scenario; Paper 1 §13).

    Args:
        area: Baseline study area (one data package version).
        scenario: Overlay to apply.

    Returns:
        The changed study area and a record of every change, in the order of application
        (module docstring; OQ-30 proposed). New edges and edge changes are applied to the
        network (#79); severities and population changes are recorded, not applied.

    Raises:
        ScenarioReferenceError: If :func:`check_references` reports any problem.
    """
    if problems := check_references(area, scenario):
        raise ScenarioReferenceError(problems)
    facilities = {f.id: f for f in area.facilities}
    facility_nodes = dict(area.facility_nodes)
    facility_units = dict(area.facility_units)
    changes: list[FacilityChange] = []
    for intervention in scenario.interventions:
        if isinstance(intervention, NewFacility):
            new = intervention.facility
            node = str(intervention.node_id)
            facilities[new.id] = new
            facility_nodes[new.id] = node
            facility_units[new.id] = area.node_units[node]
            changes.append(
                FacilityChange(
                    new.id,
                    facility_units[new.id],
                    "new",
                    message("change.new_facility", node=node),
                    new.services,
                )
            )
    for intervention in scenario.interventions:
        if isinstance(intervention, CapacityChange):
            facility = facilities[intervention.facility]
            inputs = facility.capacity[intervention.service]
            before = float(getattr(inputs, intervention.capacity_input))
            after = _changed(before, intervention)
            updates: dict[str, float] = {intervention.capacity_input: after}
            if intervention.capacity_input == "staff" and inputs.staff_hours is not None:
                # A change of staff changes the staff hours in proportion, with the facility's
                # own hours per person (maintainer decision 2026-12-15, #78; KA-5).
                updates["staff_hours"] = inputs.staff_hours * after / before
            new_inputs = dataclasses.replace(inputs, **updates)  # type: ignore[arg-type]
            capacity: dict[ServiceId, CapacityInputs] = dict(facility.capacity)
            capacity[intervention.service] = new_inputs
            facilities[facility.id] = dataclasses.replace(facility, capacity=capacity)
            for name, value in updates.items():
                was = before if name == intervention.capacity_input else inputs.staff_hours
                detail = message(
                    "change.capacity",
                    service=intervention.service,
                    capacity_input=name,
                    before=was,
                    after=value,
                )
                changes.append(
                    FacilityChange(
                        facility.id,
                        facility_units.get(facility.id),
                        "capacity",
                        detail,
                        frozenset({intervention.service}),
                    )
                )
    for fid, severity in scenario.facility_severities.items():
        changes.append(
            FacilityChange(
                fid,
                facility_units.get(fid),
                "severity",
                message("change.severity", severity=severity),
                facilities[fid].services,
            )
        )
    recorded = [_recorded(i) for i in scenario.interventions if isinstance(i, PopulationChange)]
    network_edges, network, _ = _network(area, scenario)
    disruption = scenario.network_disruption
    new_edges = {i.id for i in scenario.interventions if isinstance(i, NewEdge)}
    for eid in sorted(set(disruption.affected_link_ids) & new_edges if disruption else ()):
        # Interventions before disruptions (OQ-30): the edge is added, then closed. Reported so
        # it is never ignored silently.
        network.append(EdgeRecord(eid, message("change.new_edge_closed", edge=eid)))
    changed = dataclasses.replace(
        area,
        facilities=tuple(facilities.values()),
        facility_nodes=facility_nodes,
        facility_units=facility_units,
        edges=network_edges,
    )
    return OverlayResult(
        area=changed,
        changes=tuple(changes),
        closed_edges=frozenset(disruption.affected_link_ids) if disruption else frozenset(),
        closed_modes=frozenset(disruption.modes) if disruption else frozenset(),
        recorded=tuple(recorded),
        network=tuple(network),
        closed_directions=dict(disruption.directions) if disruption else {},
    )


_FORWARD_CLOSED = ("bothDirections", "inDirection")
_BACKWARD_CLOSED = ("bothDirections", "inOppositeDirection")


def open_edges(overlay: OverlayResult) -> tuple[NetworkEdge, ...]:
    """The network of ``overlay.area`` with the scenario's closures applied (ADR 0024; #78).

    A closed edge cannot be travelled by the closed modes in the closed directions (both, or
    one way, ``closed_directions``); its other modes and directions keep their times. For
    callers that search paths on the edges themselves (the Paper 1 car times with traffic per
    draw) rather than on a graph built with closures.

    Args:
        overlay: Result of :func:`apply_overlay`.

    Returns:
        The edges of ``overlay.area``, closed edges rewritten with the closed directions
        removed (a direction without a time cannot be travelled, ADR 0024).

    Spec: ADR 0016 (closed_edges), ADR 0024; Spec 01 R28.
    """
    if not overlay.closed_edges or not overlay.closed_modes:
        return tuple(overlay.area.edges)
    out = []
    for edge in overlay.area.edges:
        if edge.id not in overlay.closed_edges:
            out.append(edge)
            continue
        shut = overlay.closed_directions.get(edge.id, "bothDirections")
        modes = {*edge.travel_time_min, *(edge.reverse_travel_time_min or {})}
        forward: dict[TransportMode, float] = {}
        backward: dict[TransportMode, float | None] = {}
        for mode in modes:
            closed = mode in overlay.closed_modes
            there = edge.minutes(mode)
            back = edge.minutes(mode, forward=False)
            if there is not None and not (closed and shut in _FORWARD_CLOSED):
                forward[mode] = there
            backward[mode] = None if closed and shut in _BACKWARD_CLOSED else back
        out.append(
            dataclasses.replace(edge, travel_time_min=forward, reverse_travel_time_min=backward)
        )
    return tuple(out)


def slower_roads(scenario: Scenario) -> tuple[list[str], frozenset[str]]:
    """Describe scenario D in words: roads made slower by the same percent (OQ-44; #199).

    The relative travel-time increases of the scenario are grouped by mode and percent, one
    sentence per group, for example "if roads E01, E02 take 20% longer by car". Other network
    changes (decreases, minutes, speeds, new edges) are described edge by edge elsewhere.

    Args:
        scenario: The scenario.

    Returns:
        The sentences, in mode then percent order, and the edge ids they cover.

    Spec: Spec 01 R28 (scenario D, OQ-44).
    """
    groups: dict[tuple[str, float], list[str]] = {}
    for change in scenario.interventions:
        if (
            isinstance(change, EdgeChange)
            and change.quantity is EdgeQuantity.TRAVEL_TIME
            and change.change is ChangeMode.RELATIVE
            and change.amount > 0
        ):
            groups.setdefault((change.mode.value, change.amount), []).append(change.edge)
    lines = [
        message(f"change.slower_roads_{mode}", edges=", ".join(sorted(edges)), amount=f"{amount:g}")
        for (mode, amount), edges in sorted(groups.items())
    ]
    covered = frozenset(e for edges in groups.values() for e in edges)
    return lines, covered
