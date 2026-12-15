"""Physical, functional and effective capacity, and supply (Paper 1 §7).

Allocation is **2SFCA** (OQ-2, decided): each facility's functional capacity is shared among
the units and groups that reach it, in proportion to access-weighted demand; shares sum to the
facility's capacity. Allocation sits behind :class:`CapacityAllocator` so that alternatives
(3SFCA, N-2a; constrained allocation for sensitivity only, N-2b) can be added without changing
callers (Spec 00 §5). Implemented: physical and functional capacity by the bottleneck rule and
the source ladder, with the bottleneck component and throughput warnings
(:func:`capacity_from_inputs`; Spec 01 R15–R18, OQ-42), and the 2SFCA allocator with
all-residents competition and the split of demand into car-access classes
(:class:`TwoStepAllocator`, :func:`split_by_car_access`; Spec 01 R19, R20).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from solidaritynode_core.capacity.allocation import (
    ALL_RESIDENTS,
    Allocation,
    SupplyChangeCauses,
    TwoStepAllocator,
    share_supply_change,
    split_by_car_access,
)
from solidaritynode_core.capacity.physical import (
    DECLARED_MAXIMUM,
    RULE,
    SOURCE_LADDER,
    CapacityComponent,
    CapacityExplanation,
    CapacityResult,
    FacilityServiceInputs,
    SourceLevel,
    ThroughputWarning,
    capacity_from_inputs,
)
from solidaritynode_core.model import Facility, IndexedValues, Service

__all__ = [
    "ALL_RESIDENTS",
    "DECLARED_MAXIMUM",
    "RULE",
    "SOURCE_LADDER",
    "Allocation",
    "CapacityAllocator",
    "CapacityComponent",
    "CapacityExplanation",
    "CapacityResult",
    "FacilityServiceInputs",
    "FunctionalCapacityModel",
    "SourceLevel",
    "SupplyChangeCauses",
    "ThroughputWarning",
    "TwoStepAllocator",
    "capacity_from_inputs",
    "share_supply_change",
    "split_by_car_access",
]


class FunctionalCapacityModel(Protocol):
    """Physical and functional capacity (Paper 1 §7; Spec 00 §4.1).

    The Paper 1 implementation is :func:`capacity_from_inputs`, which works on the inputs of each
    facility and service with their source levels rather than on entities.
    """

    def physical_capacity(
        self, facilities: Sequence[Facility], services: Sequence[Service]
    ) -> IndexedValues:
        """Return ``C_f^physical`` in service units per week, dims ``(facility, service)``."""
        ...

    def functional_capacity(
        self, physical_capacity: IndexedValues, availability: IndexedValues
    ) -> IndexedValues:
        """Return ``C_f^functional`` from physical capacity and availability.

        Args:
            physical_capacity: Dims ``(facility, service[, sample])``.
            availability: Dims ``(facility[, sample])``, shares in ``[0, 1]``.

        Returns:
            Service units per period, dims ``(facility, service[, sample])``.
        """
        ...


class CapacityAllocator(Protocol):
    """Allocate facility capacity to units and groups (Paper 1 §7; OQ-2 decided: 2SFCA).

    Baseline implementation: 2SFCA. N-2a (3SFCA) and N-2b (constrained allocation, sensitivity
    only) are future alternatives. Allocation never redistributes demand after a capacity loss
    (Paper 3 excludes adaptive redistribution; OQ-2 rationale).
    """

    def allocate(
        self,
        functional_capacity: IndexedValues,
        demand: IndexedValues,
        access_weights: IndexedValues,
    ) -> Allocation:
        """Allocate functional capacity to demand points, groups and car-access classes.

        Args:
            functional_capacity: Dims ``(facility, service[, sample])``.
            demand: Demand per class, dims ``(unit, group, class, service[, sample])``, over
                all package demand points and including all residents (``ALL``).
            access_weights: Class weights, dims ``(unit, facility, group, class, service
                [, sample])`` (OQ-5, R11, R12).

        Returns:
            The :class:`Allocation`: ratio per facility, supply per point, group and class,
            and facilities that no demand reaches.
        """
        ...
