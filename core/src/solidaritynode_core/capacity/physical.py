"""Physical and functional capacity: bottleneck rule and source ladder (Spec 01 R15–R18; OQ-42).

**Bottleneck rule** (R15): the physical capacity of a facility for a service is the smallest of
input × productivity over the capacity components that apply to the service (places, staff hours,
opening hours), in service units per week. The component that gives the minimum is the
**bottleneck**, used in explanations ("limited by staff").

**Source ladder** (R16; OQ-42, amended 2026-12-10): each input records the level of its source.
From the most to the least reliable: actual facility data, the municipality's declaration,
regulatory data, an expert estimate (:data:`SOURCE_LADDER`). The rule takes the level of its
weakest input. A **declared maximum** replaces the rule when its own level is at least as good
as the rule's; on a tie the declared maximum is kept, since it states the maximum directly while
the rule also depends on an assumed productivity. Productivity is not part of the level: its
uncertainty enters through its own distribution.

**Functional capacity** (R17) is physical capacity × availability, the share of a typical week
in which the capacity is there; it is not a disruption (Paper 3). **Actual throughput** (R18) is
a check, never capacity: when it exceeds physical capacity, a warning names the facility and
service.

Productivity and availability may be Monte Carlo draws (1-D arrays of one length); the outputs
then carry a ``sample`` dimension.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Hashable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np
import numpy.typing as npt

from solidaritynode_core.model import IndexedValues
from solidaritynode_core.model.notation import Dim

__all__ = [
    "DECLARED_MAXIMUM",
    "RULE",
    "SOURCE_LADDER",
    "CapacityComponent",
    "CapacityExplanation",
    "CapacityResult",
    "FacilityServiceInputs",
    "SourceLevel",
    "ThroughputWarning",
    "capacity_from_inputs",
]


class CapacityComponent(StrEnum):
    """Capacity component of the bottleneck rule (Spec 01 R15; OQ-42)."""

    PLACES = "places"
    STAFF_HOURS = "staff_hours"
    OPENING_HOURS = "opening_hours"


class SourceLevel(StrEnum):
    """Level of the source of a facility input (Spec 01 R16; OQ-42; ADR 0013 schema 2.1)."""

    FACILITY_DATA = "facility_data"
    DECLARED = "declared"
    REGULATORY = "regulatory"
    EXPERT = "expert"


SOURCE_LADDER: tuple[SourceLevel, ...] = (
    SourceLevel.FACILITY_DATA,
    SourceLevel.DECLARED,
    SourceLevel.REGULATORY,
    SourceLevel.EXPERT,
)
"""Source levels from the most to the least reliable (OQ-42, amended 2026-12-10: actual
facility data before the municipality's declaration)."""

DECLARED_MAXIMUM = "declared_maximum"
"""Value of :attr:`CapacityExplanation.source` when the declared maximum is used."""
RULE = "bottleneck_rule"
"""Value of :attr:`CapacityExplanation.source` when the bottleneck rule is used."""


def _rank(level: SourceLevel) -> int:
    return SOURCE_LADDER.index(level)


@dataclass(frozen=True)
class FacilityServiceInputs:
    """Capacity inputs of one facility and service, with their source levels (Spec 01 §4.1).

    Args:
        facility: Facility id.
        service: Service id.
        inputs: Per component, the weekly input: places, staff hours per week, opening hours
            per week (from the weekly pattern, OQ-39). Components the service does not use may
            be missing.
        levels: Source level of each given input.
        declared_max_week: Declared maximum in service units per week, if any.
        declared_level: Source level of the declared maximum (required with it).
        throughput_week: Services actually delivered in a typical week, if known: a check,
            never capacity (R18).

    Raises:
        ValueError: On a negative value, an input without a level, or a declared maximum
            without a level.
    """

    facility: Hashable
    service: Hashable
    inputs: Mapping[CapacityComponent, float]
    levels: Mapping[CapacityComponent, SourceLevel]
    declared_max_week: float | None = None
    declared_level: SourceLevel | None = None
    throughput_week: float | None = None

    def __post_init__(self) -> None:
        """Check values and levels."""
        values = [*self.inputs.values(), self.declared_max_week or 0.0, self.throughput_week or 0.0]
        if any(v < 0 for v in values):
            raise ValueError(
                f"{self.facility}/{self.service}: capacity inputs must not be negative"
            )
        if missing := [c.value for c in self.inputs if c not in self.levels]:
            raise ValueError(f"{self.facility}/{self.service}: no source level for {missing}")
        if (self.declared_max_week is None) != (self.declared_level is None):
            raise ValueError(
                f"{self.facility}/{self.service}: a declared maximum needs its source level"
            )


@dataclass(frozen=True)
class CapacityExplanation:
    """Where a facility's capacity for a service comes from (Spec 01 §8.4; R15, R16).

    Attributes:
        facility: Facility id.
        service: Service id.
        source: :data:`RULE` or :data:`DECLARED_MAXIMUM`.
        level: Source level of the value used (for the rule, its weakest input).
        bottleneck: The component that limits the rule in most draws (``None`` when the
            declared maximum is used).
        bottleneck_share: Share of draws in which it is the bottleneck (1 without draws).
        rule_level: Source level of the rule, also when the declared maximum is used.
    """

    facility: Hashable
    service: Hashable
    source: str
    level: SourceLevel
    bottleneck: CapacityComponent | None
    bottleneck_share: float
    rule_level: SourceLevel


@dataclass(frozen=True)
class ThroughputWarning:
    """Actual throughput above physical capacity (Spec 01 R18; OQ-42).

    Attributes:
        facility: Facility id.
        service: Service id.
        throughput_week: Services delivered per week.
        share_of_draws: Share of draws in which throughput exceeds physical capacity.
    """

    facility: Hashable
    service: Hashable
    throughput_week: float
    share_of_draws: float


@dataclass(frozen=True)
class CapacityResult:
    """Physical and functional capacity with explanations and warnings (Spec 01 R15–R18).

    Attributes:
        physical: Service units per week, dims ``(facility, service[, sample])``; 0 where the
            facility does not offer the service.
        functional: Physical × availability, same dims.
        explanations: One per offered facility and service.
        warnings: Throughput above physical capacity (R18).
    """

    physical: IndexedValues
    functional: IndexedValues
    explanations: tuple[CapacityExplanation, ...] = field(default=())
    warnings: tuple[ThroughputWarning, ...] = field(default=())


def _draws(value: npt.ArrayLike, what: str) -> npt.NDArray[np.float64]:
    array = np.atleast_1d(np.asarray(value, dtype=np.float64))
    if array.ndim != 1:
        raise ValueError(f"{what} is a number or a 1-D array of draws")
    return array


def capacity_from_inputs(
    rows: Sequence[FacilityServiceInputs],
    *,
    components: Mapping[Hashable, Collection[CapacityComponent]],
    productivity: Mapping[tuple[Hashable, CapacityComponent], npt.ArrayLike],
    availability: Mapping[tuple[Hashable, Hashable], npt.ArrayLike],
    input_factors: Mapping[tuple[Hashable, Hashable, CapacityComponent | None], npt.ArrayLike]
    | None = None,
) -> CapacityResult:
    """Physical and functional capacity of every facility and service (Spec 01 R15–R18).

    Args:
        rows: Inputs per facility and service.
        components: Components that apply to each service (``parameters/services.csv``,
            ADR 0021), at least one per service.
        productivity: Service units per place, per staff hour or per opening hour per week,
            for each (service, component) used: a number or draws.
        availability: Share in ``[0, 1]`` for each (facility, service) of ``rows``: a number
            or draws (the caller resolves the most specific parameter row, ADR 0021).
        input_factors: Draws of a factor per (facility, service, component) for inputs that
            are estimates (``None`` as component: the declared maximum); an input without a
            factor is used as given, as facility data from a source are exact (OQ-45 amended
            2026-12-16).

    Returns:
        Capacity in service units per week (dims ``(facility, service[, sample])``), the source
        and bottleneck of each value, and throughput warnings.

    Raises:
        ValueError: On a missing component input, productivity or availability, an
            availability outside ``[0, 1]``, a negative productivity, draw counts that differ,
            or a facility and service given twice.

    Spec: Spec 01 R15–R18; OQ-42 (amended 2026-12-10); KA-5.
    """
    if len({(r.facility, r.service) for r in rows}) != len(rows):
        raise ValueError("a facility and service is given twice")
    factors = dict(input_factors or {})
    sizes = {len(_draws(v, "productivity")) for v in productivity.values()}
    sizes |= {len(_draws(v, "availability")) for v in availability.values()}
    sizes |= {len(_draws(v, "input factor")) for v in factors.values()}
    sizes -= {1}
    if len(sizes) > 1:
        raise ValueError(f"draws differ in count: {sorted(sizes)}")
    n = sizes.pop() if sizes else 1
    sampled = n > 1 or any(
        np.ndim(v) == 1 for v in (*productivity.values(), *availability.values(), *factors.values())
    )

    facilities = list(dict.fromkeys(r.facility for r in rows))
    services = list(dict.fromkeys(r.service for r in rows))
    physical = np.zeros((len(facilities), len(services), n))
    functional = np.zeros_like(physical)
    explanations: list[CapacityExplanation] = []
    warnings: list[ThroughputWarning] = []

    for row in rows:
        used = list(components.get(row.service, ()))
        if not used:
            raise ValueError(f"service {row.service}: no capacity component configured")
        if missing := [c.value for c in used if c not in row.inputs]:
            raise ValueError(f"{row.facility}/{row.service}: no input for {missing}")
        per_component = []
        for c in used:
            if (row.service, c) not in productivity:
                raise ValueError(f"service {row.service}: no productivity for {c.value}")
            p = np.broadcast_to(_draws(productivity[(row.service, c)], "productivity"), (n,))
            if (p < 0).any():
                raise ValueError(f"service {row.service}: productivity must not be negative")
            f = np.broadcast_to(
                _draws(factors.get((row.facility, row.service, c), 1.0), "input factor"), (n,)
            )
            per_component.append(row.inputs[c] * f * p)
        stacked = np.stack(per_component)  # (component, draw)
        rule = stacked.min(axis=0)
        rule_level = max((row.levels[c] for c in used), key=_rank)

        if (
            row.declared_max_week is not None
            and row.declared_level is not None
            and _rank(row.declared_level) <= _rank(rule_level)
        ):
            value = row.declared_max_week * np.broadcast_to(
                _draws(factors.get((row.facility, row.service, None), 1.0), "input factor"),
                (n,),
            )
            explanations.append(
                CapacityExplanation(
                    row.facility,
                    row.service,
                    DECLARED_MAXIMUM,
                    row.declared_level,
                    None,
                    1.0,
                    rule_level,
                )
            )
        else:
            value = rule
            counts = Counter(int(i) for i in stacked.argmin(axis=0))
            index, count = counts.most_common(1)[0]
            explanations.append(
                CapacityExplanation(
                    row.facility, row.service, RULE, rule_level, used[index], count / n, rule_level
                )
            )

        key = (row.facility, row.service)
        if key not in availability:
            raise ValueError(f"{row.facility}/{row.service}: no availability")
        a = np.broadcast_to(_draws(availability[key], "availability"), (n,))
        if ((a < 0) | (a > 1)).any():
            raise ValueError(f"{row.facility}/{row.service}: availability must lie in [0, 1]")
        i, j = facilities.index(row.facility), services.index(row.service)
        physical[i, j] = value
        functional[i, j] = value * a

        if row.throughput_week is not None:
            above = row.throughput_week > value
            if above.any():
                warnings.append(
                    ThroughputWarning(
                        row.facility, row.service, row.throughput_week, float(above.mean())
                    )
                )

    coords: dict[Dim, Sequence[Hashable]] = {Dim.FACILITY: facilities, Dim.SERVICE: services}
    if sampled:
        coords[Dim.SAMPLE] = list(range(n))
    attrs = {"unit": "service units per week", "period": "P1W"}

    def wrap(values: npt.NDArray[np.float64], name: str) -> IndexedValues:
        return IndexedValues(values if sampled else values[..., 0], coords, name=name, attrs=attrs)

    return CapacityResult(
        physical=wrap(physical, "physical_capacity"),
        functional=wrap(functional, "functional_capacity"),
        explanations=tuple(explanations),
        warnings=tuple(warnings),
    )
