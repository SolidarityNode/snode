"""Immutable domain entities (Spec 00 §3).

Entities hold inputs and identifiers only. They contain no methodology: how accessibility,
capacity, need or vulnerability are computed from them belongs to the modules and is partly
open (see ``docs/specs/open-questions.md``).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Literal, Protocol, runtime_checkable

from solidaritynode_core.model.ids import FacilityId, GroupId, ScenarioId, ServiceId, UnitId
from solidaritynode_core.model.opening_hours import WeeklyHours
from solidaritynode_core.model.quantity import ServiceUnit
from solidaritynode_core.model.uncertain import Uncertain

__all__ = [
    "CapacityChange",
    "CapacityChangeMode",
    "CapacityInputs",
    "ChangeMode",
    "EdgeChange",
    "EdgeQuantity",
    "Facility",
    "FacilityFunctionalState",
    "GeoInterface",
    "GroupProfiles",
    "Intervention",
    "NetworkDisruption",
    "NewEdge",
    "NewFacility",
    "PopulationChange",
    "PopulationGroup",
    "Rationing",
    "ReferenceScenarioLevel",
    "Scenario",
    "ScenarioKind",
    "Service",
    "SpatialUnit",
    "TransportMode",
]


@runtime_checkable
class GeoInterface(Protocol):
    """Any geometry exposing the ``__geo_interface__`` protocol (for example Shapely objects).

    Keeps ``core`` free of a hard dependency on a geometry library at this stage (ADR 0003).
    """

    @property
    def __geo_interface__(self) -> Mapping[str, Any]:
        """Return a GeoJSON-like mapping."""
        ...


def _freeze[K, V](mapping: Mapping[K, V]) -> Mapping[K, V]:
    return MappingProxyType(dict(mapping))


# ---------------------------------------------------------------------------------------------
# Spatial units and groups
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SpatialUnit:
    """Spatial unit ``i`` (Spec 00 §3; Paper 1 §4; OQ-1, OQ-22).

    Demand, supply and gap belong to the spatial unit (OQ-1). The code stays generic; the first
    application uses the Greek postal code (ΤΚ, ταχυδρομικός κώδικας; #201, OQ-58).

    Attributes:
        id: Unit identifier.
        geometry: Unit geometry (any ``__geo_interface__`` object), or ``None`` when only
            attributes are used.
        population_by_group: Persons per group (Paper 1 §4, ELSTAT; ``INPUT``, unit × group).
            Groups may overlap (OQ-6, open), so these counts must not be summed across groups
            to get the unit population.
    """

    id: UnitId
    geometry: GeoInterface | None = None
    population_by_group: Mapping[GroupId, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate non-negative finite populations and freeze the mapping."""
        for group, count in self.population_by_group.items():
            if not math.isfinite(count) or count < 0:
                raise ValueError(f"population of group {group!r} must be finite and >= 0")
        object.__setattr__(self, "population_by_group", _freeze(self.population_by_group))


@dataclass(frozen=True, slots=True)
class GroupProfiles:
    """The three descriptive profiles of a population group (Spec 00 §3; Paper 1 §4).

    Content and sources are open (OQ-6). They are kept as free-text descriptions until the
    group definitions are specified.

    Attributes:
        demographic: How many people belong to the group.
        mobility: How the group can travel (relates to transport modes, OQ-5).
        demand: How likely the group is to use the service (visible use, OQ-8).
    """

    demographic: str = ""
    mobility: str = ""
    demand: str = ""


@dataclass(frozen=True, slots=True)
class PopulationGroup:
    """Population group ``g`` (Spec 00 §3; Paper 1 §4; Paper 2 §7).

    A group says **who is examined**; it is not a measure of need and not a measure of social
    susceptibility (AGENTS.md invariants 4 and 5). Groups may overlap (OQ-6, open).

    Attributes:
        id: Group identifier.
        name: Display name (terminology: OQ-22).
        definition_rule: Human-readable rule, for example ``"Age >= 65"`` (thresholds: OQ-6).
        definition_indicators: Names of indicators used in the definition. They must never be
            reused as Social Susceptibility evidence (Paper 2 §7, OQ-9); see
            :meth:`check_susceptibility_indicators`.
        profiles: Demographic, mobility and demand profiles.
    """

    id: GroupId
    name: str
    definition_rule: str
    definition_indicators: frozenset[str] = frozenset()
    profiles: GroupProfiles = field(default_factory=GroupProfiles)

    def check_susceptibility_indicators(self, indicators: frozenset[str]) -> None:
        """Enforce Paper 2 §7 / OQ-9: no group-definition indicator is reused as evidence.

        Args:
            indicators: Indicator names proposed as Social Susceptibility evidence for this
                group (for any service).

        Raises:
            ValueError: If any indicator is also a definition indicator of the group.
        """
        reused = indicators & self.definition_indicators
        if reused:
            raise ValueError(
                f"indicators {sorted(reused)} define group {self.id!r} and cannot be reused as "
                "Social Susceptibility evidence (Paper 2 §7, OQ-9)"
            )


# ---------------------------------------------------------------------------------------------
# Services, facilities and transport
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Service:
    """Service ``s`` (Spec 00 §3; OQ-24 decided; OQ-26 approach decided, values open).

    Attributes:
        id: Service identifier.
        name: Display name.
        unit: The service unit in which need and capacity are measured (OQ-24).
        max_acceptable_wait: Maximum acceptable waiting time; a request not fulfilled within it
            counts as unmet need (OQ-26). The value is set with domain experts in
            configuration, never in code; ``None`` means "not yet set". Whether it differs by
            group is open (OQ-26).
    """

    id: ServiceId
    name: str
    unit: ServiceUnit
    max_acceptable_wait: timedelta | None = None

    def __post_init__(self) -> None:
        """Validate that a configured waiting time is positive."""
        if self.max_acceptable_wait is not None and self.max_acceptable_wait <= timedelta(0):
            raise ValueError("max_acceptable_wait must be positive")


class TransportMode(StrEnum):
    """Transport mode ``m`` (Spec 00 §2; Paper 1 §3.4).

    Modes combine for a group through car-access classes (OQ-5).
    """

    WALK = "walk"
    PUBLIC_TRANSPORT = "public_transport"
    CAR = "car"


@dataclass(frozen=True, slots=True)
class CapacityInputs:
    """Inputs to physical capacity ``C_f^physical`` (Paper 1 §7).

    They combine by the bottleneck rule of OQ-42 (Spec 01 R15), implemented in ``capacity``.

    Attributes:
        places: Places or beds, if relevant.
        staff: Staff (for example full-time equivalents).
        throughput: Service units actually delivered in a typical week, if known; a check
            against capacity, never capacity itself (OQ-42).
        staff_hours: Staff hours per week (the staff component of OQ-42), if known.
        opening_hours: Hours open per week (the opening-hours component of OQ-42), if known.
        sources: Source-ladder level (``facility_data``, ``declared``, ``regulatory``,
            ``expert``; Spec 01 R16) of each given input, by input name (``places``,
            ``staff_hours``, ``opening_hours``). Set for a facility a scenario adds, where the
            user chooses it (#78); empty for package facilities, whose levels are in the
            package tables.
    """

    places: float | None = None
    staff: float | None = None
    throughput: float | None = None
    staff_hours: float | None = None
    opening_hours: float | None = None
    sources: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate that given inputs are finite and non-negative, and freeze the sources."""
        for name in CAPACITY_INPUTS:
            value = getattr(self, name)
            if value is not None and (not math.isfinite(value) or value < 0):
                raise ValueError(f"{name} must be finite and >= 0")
        if self.opening_hours is not None and self.opening_hours > 168:
            raise ValueError("opening_hours must be at most 168 hours per week")
        for name, level in self.sources.items():
            if name not in ("places", "staff_hours", "opening_hours"):
                raise ValueError(f"no source level for {name!r}")
            if level not in SOURCE_LEVELS:
                raise ValueError(f"unknown source level {level!r}")
        object.__setattr__(self, "sources", MappingProxyType(dict(self.sources)))


CAPACITY_INPUTS = ("places", "staff", "throughput", "staff_hours", "opening_hours")
"""Capacity inputs a scenario may change (Paper 1 §13; ADR 0016, #78)."""
SOURCE_LEVELS = ("facility_data", "declared", "regulatory", "expert")
"""Source-ladder levels of facility inputs, best first (OQ-42, Spec 01 R16)."""


class FacilityFunctionalState(StrEnum):
    """Facility functional state (Paper 4 §5; Spec 00 §4.4).

    Cycle: Normal → Under Pressure → Degraded → Critical → Recovering → Normal. How the state
    is derived from operational indicators (rules or learned) is open (OQ-17).
    """

    NORMAL = "normal"
    UNDER_PRESSURE = "under_pressure"
    DEGRADED = "degraded"
    CRITICAL = "critical"
    RECOVERING = "recovering"


@dataclass(frozen=True, slots=True)
class Facility:
    """Facility ``f`` (Spec 00 §3; Paper 1 §7).

    A facility's state is never automatically a spatial unit's service loss (AGENTS.md
    invariant 3): coverage is computed at the network level.

    Attributes:
        id: Facility identifier.
        name: Display name.
        facility_type: Type label (for example ``"health_centre"``).
        services: Services offered.
        location: Location geometry, or ``None``.
        capacity: Inputs to physical capacity, per service.
        operating_hours: Opening hours as written in the data (kept for display), if known.
        weekly_hours: The same hours as a weekly pattern (OQ-39: weekly pattern only), when the
            text follows the template's format; ``None`` otherwise.
        service_hours: Weekly pattern of the services that have their own hours at the facility
            (OQ-39: weekly pattern only); a service may close earlier than the facility.
        availability: Availability of the facility (``PARAMETER``, Paper 1 §7), uncertain.
    """

    id: FacilityId
    name: str
    facility_type: str
    services: frozenset[ServiceId]
    location: GeoInterface | None = None
    capacity: Mapping[ServiceId, CapacityInputs] = field(default_factory=dict)
    operating_hours: str | None = None
    weekly_hours: WeeklyHours | None = None
    service_hours: Mapping[ServiceId, WeeklyHours] = field(default_factory=dict)
    availability: Uncertain | None = None

    def __post_init__(self) -> None:
        """Validate that capacity and hours are of offered services; freeze the mappings."""
        unknown = set(self.capacity) - set(self.services)
        if unknown:
            raise ValueError(f"capacity given for services not offered: {sorted(unknown)}")
        unknown = set(self.service_hours) - set(self.services)
        if unknown:
            raise ValueError(f"opening hours given for services not offered: {sorted(unknown)}")
        object.__setattr__(self, "capacity", _freeze(self.capacity))
        object.__setattr__(self, "service_hours", _freeze(self.service_hours))


# ---------------------------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------------------------


class ScenarioKind(StrEnum):
    """Kind of scenario ``c`` (Paper 1 §13; Paper 3 §7–10). One engine serves both (Spec 00 §5)."""

    COUNTERFACTUAL = "counterfactual"
    DISRUPTION = "disruption"


class Rationing(StrEnum):
    """How a shortage is spread among people: two bounding cases (OQ-24 decided).

    Attributes:
        UNIFORM: Everyone receives proportionally less.
        CONCENTRATED: Some are fully served, others not at all.
    """

    UNIFORM = "uniform"
    CONCENTRATED = "concentrated"


class ReferenceScenarioLevel(StrEnum):
    """Standardised reference scenario at which vulnerability is mapped (OQ-16 decided).

    How each level is constructed (which severities, which facilities) is not defined here.
    """

    MINOR = "minor"
    MODERATE = "moderate"
    SEVERE = "severe"


@dataclass(frozen=True, slots=True)
class NetworkDisruption:
    """Optional disruption of a transport network (Paper 3 §9).

    The representation of network links is provisional until the network data model is
    specified (ADR 0009, geospatial data sources).

    Attributes:
        modes: Transport modes whose network is disrupted.
        affected_link_ids: Identifiers of affected network links.
        description: Free-text description.
        directions: Link id → ``inDirection`` or ``inOppositeDirection`` for links closed one
            way only, relative to the link's drawing order (INSPIRE values, ADR 0024); a link
            not listed is closed in both directions.
    """

    modes: frozenset[TransportMode]
    affected_link_ids: frozenset[str] = frozenset()
    description: str = ""
    directions: Mapping[str, Literal["inDirection", "inOppositeDirection"]] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        """Check that one-way closures name closed links, and freeze the mapping."""
        if stray := sorted(set(self.directions) - set(self.affected_link_ids)):
            raise ValueError(f"direction given for links that are not closed: {', '.join(stray)}")
        object.__setattr__(self, "directions", MappingProxyType(dict(self.directions)))


class CapacityChangeMode(StrEnum):
    """How a capacity change is expressed (Paper 1 §13; Spec 00 §3).

    Attributes:
        ABSOLUTE: ``amount`` is in the capacity input's own unit (for example places or staff).
        RELATIVE: ``amount`` is a percentage of the baseline value (for example ``20`` for +20 %).
    """

    ABSOLUTE = "absolute"
    RELATIVE = "relative"


@dataclass(frozen=True, slots=True)
class CapacityChange:
    """What-if intervention: change one capacity input of a facility (Paper 1 §13; Spec 00 §3).

    A typed placeholder only. It records the change relative to the baseline (a scenario is an
    overlay, never a copy of the data); how it is applied to capacity and supply is not
    implemented here.

    Attributes:
        facility: Facility ``f`` whose capacity changes.
        service: Service ``s`` the change applies to.
        capacity_input: Name of the capacity input (a field of :class:`CapacityInputs`, for
            example ``"staff"``).
        mode: Absolute or relative change.
        amount: Signed change (absolute units, or percent for relative changes).
    """

    facility: FacilityId
    service: ServiceId
    capacity_input: str
    mode: CapacityChangeMode
    amount: float

    def __post_init__(self) -> None:
        """Check that the input name exists and the amount is finite."""
        if self.capacity_input not in CAPACITY_INPUTS:
            raise ValueError(f"unknown capacity input {self.capacity_input!r}")
        if not math.isfinite(self.amount):
            raise ValueError("capacity change amount must be finite")


@dataclass(frozen=True, slots=True)
class NewFacility:
    """What-if intervention: add a facility that is not in the baseline (Paper 1 §13; Spec 00 §3).

    A typed placeholder only; no behaviour.

    Attributes:
        facility: The facility to add. Its id must not exist in the baseline (checked when the
            scenario is applied, not here).
        node_id: Existing network node the new facility is reached at (stable node id of the
            data package, ADR 0016), or ``None`` when not placed on the network.
    """

    facility: Facility
    node_id: str | None = None


ChangeMode = CapacityChangeMode
"""Absolute (a signed change in the quantity's own unit) or relative (percent of the baseline)."""


class EdgeQuantity(StrEnum):
    """What an :class:`EdgeChange` changes (Paper 1 §13, §15.7).

    Attributes:
        TRAVEL_TIME: Minutes to traverse the edge.
        SPEED: Speed on the edge (km/h when absolute).
    """

    TRAVEL_TIME = "travel_time"
    SPEED = "speed"


@dataclass(frozen=True, slots=True)
class EdgeChange:
    """What-if intervention: change the travel time or speed of one edge for one mode.

    Paper 1 §13, §15.7: scenario D, "accessibility −20 %", is a relative travel-time increase on
    the edges the user selects (OQ-44, decided). Applied by the scenario overlay to both directions
    of the edge (#79); a speed in km/h needs the edge's length.

    Attributes:
        edge: Stable id of an existing edge (or of a :class:`NewEdge` of the same scenario).
        mode: Transport mode the change applies to.
        quantity: Travel time or speed.
        change: Absolute (signed change in minutes, or km/h for speed) or relative (percent).
        amount: Signed change.
    """

    edge: str
    mode: TransportMode
    quantity: EdgeQuantity
    change: ChangeMode
    amount: float

    def __post_init__(self) -> None:
        """Check that the amount is finite and a relative change keeps the value positive.

        Travel times and speeds must stay strictly positive: a road is closed with the
        scenario's closed edges, never with a change to zero.
        """
        if not math.isfinite(self.amount):
            raise ValueError("edge change amount must be finite")
        if self.change is ChangeMode.RELATIVE and self.amount <= -100:
            raise ValueError(
                f"edge {self.edge}: a relative change must be above -100 % so the "
                f"{self.quantity} stays positive; to close a road use closed edges"
            )


@dataclass(frozen=True, slots=True)
class NewEdge:
    """What-if intervention: a new network edge between two existing nodes (Paper 1 §13, §15.7).

    Added to the network by the scenario overlay, with the same time both ways (#79).

    Attributes:
        id: New stable edge id; must not exist in the baseline.
        from_node: Existing node.
        to_node: Existing node, different from ``from_node``.
        travel_time_min: Minutes to traverse it per mode (at least one mode, each > 0).
        closable: Whether disruptions of the same scenario may close it.
    """

    id: str
    from_node: str
    to_node: str
    travel_time_min: Mapping[TransportMode, float]
    closable: bool = True

    def __post_init__(self) -> None:
        """Validate the nodes and strictly positive finite times; freeze the mapping."""
        if self.from_node == self.to_node:
            raise ValueError(f"new edge {self.id}: from and to node must differ")
        if not self.travel_time_min:
            raise ValueError(f"new edge {self.id}: needs a travel time for at least one mode")
        for mode, minutes in self.travel_time_min.items():
            if not math.isfinite(minutes) or minutes <= 0:
                raise ValueError(f"new edge {self.id}: travel time for {mode} must be > 0")
        object.__setattr__(self, "travel_time_min", _freeze(self.travel_time_min))


@dataclass(frozen=True, slots=True)
class PopulationChange:
    """What-if intervention: change the population of one group in one unit (Paper 1 §13, §15.7).

    A typed placeholder only: checked and recorded, not applied (#80). Groups may overlap
    (OQ-6), so a change to one group does not change any other group. How it changes all
    residents is decided in OQ-48 (new residents, same residents or an explicit change;
    all-residents demand changes by the demand of the people who changed); the field is
    added with #80.

    Attributes:
        unit: Spatial unit.
        group: Population group.
        change: Absolute (persons) or relative (percent of the baseline count).
        amount: Signed change.
    """

    unit: UnitId
    group: GroupId
    change: ChangeMode
    amount: float

    def __post_init__(self) -> None:
        """Check that the amount is finite."""
        if not math.isfinite(self.amount):
            raise ValueError("population change amount must be finite")


type Intervention = CapacityChange | NewFacility | EdgeChange | NewEdge | PopulationChange
"""A what-if intervention of a scenario (Paper 1 §13, §15.7; Spec 00 §3).

Only capacity changes and new facilities have behaviour (:func:`~solidaritynode_core.scenarios.\
apply_overlay`); edge changes, new edges and population changes are recorded placeholders."""


@dataclass(frozen=True, slots=True)
class Scenario:
    """Scenario ``c`` (Paper 1 §13; Paper 3 §7–10; Spec 00 §3).

    Disruption severities ``DS_{f,c}`` are **scenario parameters**, not BN nodes (Spec 00
    §4.3). Examples of severity levels: 0 none, 0.25 minor, 0.5 moderate, 0.75 severe,
    1 complete.

    Attributes:
        id: Scenario identifier.
        name: Display name.
        kind: Counterfactual (Paper 1 §13) or disruption (Paper 3).
        facility_severities: ``DS_{f,c}`` in ``[0, 1]`` per affected facility; facilities not
            listed are undisrupted.
        network_disruption: Optional network disruption.
        interventions: What-if interventions relative to the baseline (Paper 1 §13, §15.7).
            Disruption scenarios may also carry them (ADR 0016).

    **Order of application** (ADR 0016; OQ-30, proposed default, to be confirmed with the
    Paper 3 spec): interventions first, in the order new facilities, capacity changes, network
    changes (edge changes, new edges), population changes; then disruptions (severities, closed
    edges), which may also hit new facilities and new edges.
        rationing: Rationing case (OQ-24); required for disruption scenarios.
        reference_level: Set when this is a standardised reference scenario (OQ-16).
        description: Free-text description.
    """

    id: ScenarioId
    name: str
    kind: ScenarioKind
    facility_severities: Mapping[FacilityId, float] = field(default_factory=dict)
    network_disruption: NetworkDisruption | None = None
    interventions: tuple[Intervention, ...] = ()
    rationing: Rationing | None = None
    reference_level: ReferenceScenarioLevel | None = None
    description: str = ""

    def __post_init__(self) -> None:
        """Validate severity bounds and required fields; freeze mapping and interventions."""
        for facility, severity in self.facility_severities.items():
            if not math.isfinite(severity) or not 0.0 <= severity <= 1.0:
                raise ValueError(
                    f"disruption severity of facility {facility!r} must be in [0, 1], "
                    f"got {severity}"
                )
        if self.kind is ScenarioKind.DISRUPTION and self.rationing is None:
            raise ValueError("a disruption scenario must state its rationing case (OQ-24)")
        if self.reference_level is not None and self.kind is not ScenarioKind.DISRUPTION:
            raise ValueError("reference scenarios are disruption scenarios (OQ-16)")
        object.__setattr__(self, "facility_severities", _freeze(self.facility_severities))
        object.__setattr__(self, "interventions", tuple(self.interventions))

    @property
    def is_reference(self) -> bool:
        """Return whether this is a standardised reference scenario (OQ-16)."""
        return self.reference_level is not None
