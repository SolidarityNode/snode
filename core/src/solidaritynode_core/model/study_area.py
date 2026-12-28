"""Study-area input container handed to registered models (Spec 00 §3, Study area, Data package).

A :class:`StudyArea` is the content of **one data package version** as the model sees it: core
and buffer units, groups, services, the facilities that are open in that version, the network
and the package's hand-check table. It is built by the caller (the backend reads it from the
database); ``core`` does no I/O. Buffer units are included so models can use cross-border
facilities and network; results are reported for core units only, while buffer demand competes
for capacity (OQ-28, Spec 01 R1). Models that read the Paper 1 parameter set also need
:class:`Paper1Inputs` (ADR 0021).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal

from solidaritynode_core.model.entities import (
    Facility,
    PopulationGroup,
    Service,
    SpatialUnit,
    TransportMode,
)
from solidaritynode_core.model.ids import FacilityId, UnitId

__all__ = [
    "HandCheck",
    "NetworkEdge",
    "NodeId",
    "Origin",
    "Paper1Inputs",
    "StudyArea",
    "UnitRole",
]

type NodeId = str
"""Stable network node identifier (Spec 00 §3, Stable identifiers)."""

type UnitRole = Literal["core", "buffer"]
"""Role of a spatial unit in the study area (Spec 00 §3, OQ-28)."""


@dataclass(frozen=True, slots=True)
class NetworkEdge:
    """Network edge with a travel time per mode and direction (Spec 00 §3, Network; ADR 0024).

    The edge is drawn from ``from_node`` to ``to_node``. ``travel_time_min`` is the time in that
    direction (ArcGIS "FT"); ``reverse_travel_time_min`` the time from ``to_node`` back to
    ``from_node`` (ArcGIS "TF", pgRouting ``reverse_cost``). Walking times are for **flat
    ground**: the slope is added when the network is searched (Spec 01 R13; OQ-36).

    Attributes:
        id: Stable edge id, the same in every package version.
        from_node: Start node.
        to_node: End node.
        travel_time_min: Minutes from ``from_node`` to ``to_node`` per mode; a missing mode means
            that direction cannot be travelled with it.
        closable: Whether scenarios may close it (data attribute; not enforced here).
        reverse_travel_time_min: Minutes from ``to_node`` to ``from_node`` per mode. ``None``
            (the default, and every package without the column): the same time both ways. In
            the mapping, ``None`` for a mode means that direction cannot be travelled with it
            (one-way); a mode not in the mapping takes the forward time (or none, if it has none).
        length_m: Length in metres, when the package gives it. Needed only to apply a speed
            change in km/h (ADR 0016; #79): the speed is the length over the time.
        zone_type: Zone type for traffic and parking (``urban``, ``peri_urban``, ``rural``) of
            the zone the edge lies in, or ``None`` when the package has no zone layer (OQ-53,
            OQ-54; #208). An edge that crosses a zone boundary is split there in the data.
        slope_pct: Slope in % from ``from_node`` to ``to_node`` (rise over horizontal distance;
            the opposite sign on the way back), or ``None`` when unknown: the edge then counts
            as flat (OQ-36).
    """

    id: str
    from_node: NodeId
    to_node: NodeId
    travel_time_min: Mapping[TransportMode, float]
    closable: bool = False
    reverse_travel_time_min: Mapping[TransportMode, float | None] | None = None
    length_m: float | None = None
    zone_type: str | None = None
    slope_pct: float | None = None

    def __post_init__(self) -> None:
        """Validate finite non-negative times, length and slope, and freeze the mappings."""
        if self.slope_pct is not None and not math.isfinite(self.slope_pct):
            raise ValueError(f"edge {self.id!r}: slope must be a finite number")
        if self.length_m is not None and not (math.isfinite(self.length_m) and self.length_m > 0):
            raise ValueError(f"edge {self.id!r}: length must be > 0 metres")
        for mode, minutes in self.travel_time_min.items():
            if not math.isfinite(minutes) or minutes < 0:
                raise ValueError(f"edge {self.id!r}: travel time for {mode} must be >= 0")
        object.__setattr__(self, "travel_time_min", MappingProxyType(dict(self.travel_time_min)))
        if self.reverse_travel_time_min is not None:
            for mode, back in self.reverse_travel_time_min.items():
                if back is not None and (not math.isfinite(back) or back < 0):
                    raise ValueError(
                        f"edge {self.id!r}: reverse travel time for {mode} must be >= 0"
                    )
            object.__setattr__(
                self,
                "reverse_travel_time_min",
                MappingProxyType(dict(self.reverse_travel_time_min)),
            )

    def minutes(self, mode: TransportMode, *, forward: bool = True) -> float | None:
        """Return the minutes to traverse the edge by ``mode`` in one direction (ADR 0024).

        As given in the data: on foot, the minutes on flat ground (OQ-36).

        Args:
            mode: Transport mode.
            forward: ``True`` for ``from_node`` → ``to_node``, ``False`` for the reverse.

        Returns:
            Minutes, or ``None`` when the edge cannot be travelled that way by ``mode``.
        """
        there = self.travel_time_min.get(mode)
        if forward:
            return there
        if self.reverse_travel_time_min is None or mode not in self.reverse_travel_time_min:
            return there
        return self.reverse_travel_time_min[mode]


@dataclass(frozen=True, slots=True)
class HandCheck:
    """One expected shortest travel time from the package's hand-check table (DP-002).

    Attributes:
        closed_edges: Edges closed when the time was derived (empty for the baseline).
        mode: Transport mode.
        unit: The unit (its centroid node).
        facility: The facility.
        travel_time_min: Expected minutes.
        direction: ``to_facility`` (unit → facility, the default and every package without the
            column) or ``from_facility`` (facility → unit), ADR 0024.
    """

    closed_edges: frozenset[str]
    mode: TransportMode
    unit: UnitId
    facility: FacilityId
    travel_time_min: float
    direction: Literal["to_facility", "from_facility"] = "to_facility"


@dataclass(frozen=True, slots=True)
class Origin:
    """A place where residents of a spatial unit start their trips (Spec 01 R13a; OQ-51).

    Attributes:
        id: Stable origin id.
        unit: The spatial unit it belongs to.
        node: The network node trips start from.
        share: Its share of the unit's residents, in (0, 1]; the shares of a unit sum to 1.
        zone_type: Zone type of the origin (OQ-54), where staff park on a staff trip; ``None``
            to use the unit's.

    Raises:
        ValueError: On a share outside (0, 1].
    """

    id: str
    unit: UnitId
    node: NodeId
    share: float
    zone_type: str | None = None

    def __post_init__(self) -> None:
        """Check the share."""
        if not 0.0 < self.share <= 1.0:
            raise ValueError(f"origin {self.id}: population share must be in (0, 1]")


ORIGIN_SHARE_TOLERANCE = 1e-6
"""How far from 1 the shares of a unit's origins may add up (rounding in a package)."""


@dataclass(frozen=True, slots=True)
class Paper1Inputs:
    """Inputs of a package version that only the Paper 1 model reads (Spec 01 §4.1, §8.3).

    Rows are the text rows of the package files, as written (ADR 0021; schema 2.1): the model
    parses them, so this container stays free of the modules that interpret them.

    Attributes:
        parameter_set_version: Version of the effective parameter set,
            ``<package_id> <package version>+local.<N>`` (ADR 0021).
        parameter_rows: Rows of ``parameters/values.csv`` (package rows plus local overrides).
        service_rows: Rows of ``parameters/services.csv``: who travels, visit length and the
            capacity components that apply, per service.
        facility_service_rows: Rows of ``tables/facility_services.csv`` with the OQ-42 columns
            (staff hours, opening hours, declared maximum, source levels), for open facilities.
        total_population: Persons per unit, all residents (Spec 01 R5; OQ-6).
        unit_municipality: Municipality of each unit, to match an ``area_id`` of the parameter
            set (ADR 0021, "Which row applies").
        unit_zone: Zone type of each unit's starting point, where staff park on a staff trip
            (OQ-53, OQ-54; #208). Empty when the package has no zone layer.
        facility_zone: Zone type of each facility, where clients park (OQ-53). Empty when the
            package has no zone layer.
        buffer_limit_min: The time limit with which the hub chose the buffer (manifest
            ``buffer.time_limit_min``, rule ``travel_time``); ``None`` when the package has none.
            The edge-effect test reruns the current situation at 3/4 of it (OQ-28 decision 3).
    """

    parameter_set_version: str
    parameter_rows: tuple[Mapping[str, str], ...]
    service_rows: tuple[Mapping[str, str], ...]
    facility_service_rows: tuple[Mapping[str, str], ...]
    total_population: Mapping[UnitId, float]
    unit_municipality: Mapping[UnitId, str]
    unit_zone: Mapping[UnitId, str] = field(default_factory=dict)
    facility_zone: Mapping[FacilityId, str] = field(default_factory=dict)
    buffer_limit_min: float | None = None

    def __post_init__(self) -> None:
        """Check populations and freeze the mappings."""
        for unit, count in self.total_population.items():
            if not math.isfinite(count) or count < 0:
                raise ValueError(f"population of unit {unit!r} must be finite and >= 0")
        for name in ("total_population", "unit_municipality", "unit_zone", "facility_zone"):
            object.__setattr__(self, name, MappingProxyType(dict(getattr(self, name))))


@dataclass(frozen=True, slots=True)
class StudyArea:
    """Inputs of one data package version, as handed to a model (Spec 00 §3).

    Attributes:
        package_id: Data package id.
        package_version: Semantic version of the data package.
        units: Core and buffer spatial units with population by group.
        unit_roles: ``core`` or ``buffer`` per unit.
        unit_nodes: Network node of each unit's population centroid.
        groups: Population groups.
        services: Services.
        facilities: Facilities **open** in this version (closed ones are left out by the
            caller).
        facility_nodes: Network node each facility is reached at.
        facility_units: Spatial unit containing each facility.
        node_units: Spatial unit containing each network node.
        edges: Network edges.
        hand_checks: Expected travel times shipped with the package, if any.
        paper1: Inputs of the Paper 1 model, when the caller provides them (#72).
        origins: The places residents start from (R13a, OQ-51); empty when the package has no
            origins layer, and then each unit's node is its one origin.
        node_elevations: Elevation in metres of the network nodes that have one (OQ-36).
        node_positions: Position ``(x, y)`` in metres of the network nodes, in the projected
            reference system of the package. With the elevations they give the slope of a new
            walking edge of a scenario (OQ-36); both are empty when the caller has none.
    """

    package_id: str
    package_version: str
    units: tuple[SpatialUnit, ...]
    unit_roles: Mapping[UnitId, UnitRole]
    unit_nodes: Mapping[UnitId, NodeId]
    groups: tuple[PopulationGroup, ...]
    services: tuple[Service, ...]
    facilities: tuple[Facility, ...]
    facility_nodes: Mapping[FacilityId, NodeId]
    facility_units: Mapping[FacilityId, UnitId]
    node_units: Mapping[NodeId, UnitId]
    edges: tuple[NetworkEdge, ...]
    hand_checks: tuple[HandCheck, ...] = field(default=())
    paper1: Paper1Inputs | None = None
    origins: tuple[Origin, ...] = field(default=())
    node_elevations: Mapping[NodeId, float] = field(default_factory=dict)
    node_positions: Mapping[NodeId, tuple[float, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Check that every unit and facility is placed on the network."""
        unit_ids = {u.id for u in self.units}
        if missing := unit_ids - set(self.unit_nodes):
            raise ValueError(f"units without a centroid node: {sorted(missing)}")
        if missing := unit_ids - set(self.unit_roles):
            raise ValueError(f"units without a role: {sorted(missing)}")
        facility_ids = {f.id for f in self.facilities}
        if lost := facility_ids - set(self.facility_nodes):
            raise ValueError(f"facilities without a network node: {sorted(lost)}")
        if self.origins:
            # With an origins layer every unit has origins whose shares sum to 1 (R13a, OQ-51).
            shares: dict[UnitId, float] = {}
            for o in self.origins:
                if o.unit not in unit_ids:
                    raise ValueError(f"origin {o.id}: unknown unit {o.unit}")
                shares[o.unit] = shares.get(o.unit, 0.0) + o.share
            if missing := unit_ids - set(shares):
                raise ValueError(f"units without an origin: {sorted(missing)}")
            if off := sorted(u for u, t in shares.items() if abs(t - 1.0) > ORIGIN_SHARE_TOLERANCE):
                raise ValueError(f"origin shares do not sum to 1 for units {off}")
        for name in (
            "unit_roles",
            "unit_nodes",
            "facility_nodes",
            "facility_units",
            "node_units",
            "node_elevations",
            "node_positions",
        ):
            object.__setattr__(self, name, MappingProxyType(dict(getattr(self, name))))

    @property
    def core_units(self) -> tuple[SpatialUnit, ...]:
        """Return the core units, the only ones results are reported for (OQ-28)."""
        return tuple(u for u in self.units if self.unit_roles[u.id] == "core")

    def slope_between(self, start: NodeId, end: NodeId) -> float | None:
        """Return the slope in % from ``start`` to ``end``, from the elevation of the two nodes.

        For an edge a scenario adds, which has no slope of its own (OQ-36, 2026-12-26): the
        difference of the elevations over the horizontal distance between the nodes in a
        straight line, as the new edge is drawn.

        Args:
            start: Network node.
            end: Network node.

        Returns:
            Percent, positive uphill; ``None`` when an elevation or a position is unknown or the
            two nodes lie at the same place, and the edge counts as flat.

        Spec: Spec 01 R13; OQ-36.
        """
        if not all(n in self.node_elevations and n in self.node_positions for n in (start, end)):
            return None
        distance = math.dist(self.node_positions[start], self.node_positions[end])
        if distance == 0:
            return None
        return 100 * (self.node_elevations[end] - self.node_elevations[start]) / distance
