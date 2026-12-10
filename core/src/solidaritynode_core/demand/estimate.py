"""Estimated demand for all residents and per group (Spec 01 §4.3, R5–R7; Paper 1 §6).

Demand is **visible use under average conditions** (OQ-8): the people of a unit who make
requests in a typical week, times the service units each requests (OQ-24, OQ-25):

``D_{i,g,s} = Pop_{i,g} · r_{g,s} · k_{g,s}``, in service units of ``s`` per week (``P1W``).

It is computed at two levels (OQ-6, R6): **all residents** (group ``ALL``), who compete for
capacity, and each **group**, for the group's own result. Groups are lenses on the same
population and are never summed (R8). A group whose demand exceeds the demand of all residents
of its unit is **reported, not clipped** (R7), on every Monte Carlo draw.

Arrays are combined by dimension name with :mod:`xarray`, so a ``sample`` dimension in the rate
or the intensity (Monte Carlo draws, R23) is carried to the result.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass

import numpy as np
import xarray as xr

from solidaritynode_core.model import IndexedValues
from solidaritynode_core.model.notation import Dim

__all__ = [
    "ALL_RESIDENTS",
    "ESTIMATED",
    "DemandEstimate",
    "GroupAboveTotal",
    "PopulationDemandEstimator",
    "estimate_demand",
]

ALL_RESIDENTS = "ALL"
"""Group label of the all-residents lens (ADR 0021; OQ-6)."""

ESTIMATED = "Estimated"
"""Label of every demand value: estimated, never observed (R6, R30; invariant 4)."""

_UNIT, _GROUP, _SERVICE, _SAMPLE = (
    Dim.UNIT.value,
    Dim.GROUP.value,
    Dim.SERVICE.value,
    Dim.SAMPLE.value,
)


def _check(values: IndexedValues, allowed: set[Dim], required: set[Dim], what: str) -> None:
    dims = set(values.dims)
    if not required <= dims or not dims <= allowed | {Dim.SAMPLE}:
        need = ", ".join(sorted(d.value for d in required))
        raise ValueError(f"{what} needs dims ({need}) and optionally sample, got {values.dims}")


def _wrap(data: xr.DataArray, name: str, attrs: dict[str, str]) -> IndexedValues:
    tail = [_SAMPLE] if _SAMPLE in data.dims else []
    data = data.transpose(_UNIT, _GROUP, _SERVICE, *tail).copy()
    data.name = name
    data.attrs = attrs
    return IndexedValues.from_dataarray(data)


class PopulationDemandEstimator:
    """``Pop × r × k`` at two levels (Spec 01 R6); implements :class:`DemandEstimator`."""

    def people_making_requests(
        self, population: IndexedValues, demand_rate: IndexedValues
    ) -> IndexedValues:
        """Return the people who make requests in a typical week (Spec 01 R6; OQ-8).

        Args:
            population: Persons, dims ``(unit, group)``, with the group ``ALL`` for all
                residents (R5). Must not be negative.
            demand_rate: Share in ``[0, 1]`` that makes requests in a week, dims
                ``(group, service)`` and optionally ``unit`` (an area-specific rate, ADR 0021)
                and ``sample``.

        Returns:
            Persons, dims ``(unit, group, service[, sample])``. Not people with need (OQ-8).

        Raises:
            ValueError: On wrong dimensions, labels that do not match, a negative population or
                a rate outside ``[0, 1]``.

        Spec: Spec 01 R6; OQ-8.
        """
        _check(population, {Dim.UNIT, Dim.GROUP}, {Dim.UNIT, Dim.GROUP}, "population")
        _check(
            demand_rate, {Dim.UNIT, Dim.GROUP, Dim.SERVICE}, {Dim.GROUP, Dim.SERVICE}, "demand rate"
        )
        pop = population.to_dataarray()
        rate = demand_rate.to_dataarray()
        if bool((pop < 0).any()):
            raise ValueError("population must not be negative")
        if not bool(((rate >= 0) & (rate <= 1)).all()):
            raise ValueError("demand rates are shares and must lie in [0, 1]")
        if not _shared_match(pop, rate):
            raise ValueError("population and demand rate differ in their unit or group labels")
        return _wrap(pop * rate, "people_making_requests", {"unit": "persons", "period": "P1W"})

    def estimated_demand(
        self, people_making_requests: IndexedValues, intensity: IndexedValues
    ) -> IndexedValues:
        """Return estimated demand in service units per week (Spec 01 R6; OQ-24, OQ-25).

        Args:
            people_making_requests: Persons, dims ``(unit, group, service[, sample])``.
            intensity: ``k_{g,s}``, service units per person per week, dims
                ``(group, service[, sample])``. Must not be negative.

        Returns:
            Service units of each service per week, dims ``(unit, group, service[, sample])``,
            labelled ``Estimated``.

        Raises:
            ValueError: On wrong dimensions, labels that do not match or a negative intensity.

        Spec: Spec 01 R6; OQ-24, OQ-25.
        """
        _check(intensity, {Dim.GROUP, Dim.SERVICE}, {Dim.GROUP, Dim.SERVICE}, "intensity")
        people = people_making_requests.to_dataarray()
        k = intensity.to_dataarray()
        if bool((k < 0).any()):
            raise ValueError("intensity must not be negative")
        if not _shared_match(people, k):
            raise ValueError("people and intensity differ in their group or service labels")
        attrs = {"unit": "service units per week", "period": "P1W", "label": ESTIMATED}
        return _wrap(people * k, "estimated_demand", attrs)


def _shared_match(a: xr.DataArray, b: xr.DataArray) -> bool:
    """Whether every dimension shared by ``a`` and ``b`` has the same set of labels."""
    return all(
        set(a.coords[d].values.tolist()) == set(b.coords[d].values.tolist())
        for d in set(a.dims) & set(b.dims)
    )


@dataclass(frozen=True)
class GroupAboveTotal:
    """A group whose demand exceeds all residents' demand in a unit (Spec 01 R7).

    Attributes:
        unit: Spatial unit (or demand point).
        group: Group.
        service: Service.
        draws: Number of draws in which it happens (1 without a ``sample`` dimension).
        largest_excess: Largest ``D_group − D_all`` over those draws, service units per week.
    """

    unit: Hashable
    group: Hashable
    service: Hashable
    draws: int
    largest_excess: float


@dataclass(frozen=True)
class DemandEstimate:
    """Estimated demand and the R7 check (Spec 01 R6, R7).

    Attributes:
        demand: Service units per week, dims ``(unit, group, service[, sample])``, including
            ``ALL``; labelled ``Estimated``. Values are never clipped.
        above_total: Every unit, group and service where the group's demand exceeds the
            demand of all residents, with the number of draws (R7).
    """

    demand: IndexedValues
    above_total: tuple[GroupAboveTotal, ...]


def estimate_demand(
    population: IndexedValues, demand_rate: IndexedValues, intensity: IndexedValues
) -> DemandEstimate:
    """Estimated demand at both levels with the group ≤ all-residents check (Spec 01 R6, R7).

    Args:
        population: Persons, dims ``(unit, group)``, including ``ALL``.
        demand_rate: Shares, dims ``(group, service)`` plus optionally ``unit`` and ``sample``.
        intensity: Service units per person per week, dims ``(group, service[, sample])``.

    Returns:
        The demand and the list of groups above the total; a violation is reported, never
        clipped (R7).

    Raises:
        ValueError: As :class:`PopulationDemandEstimator`, or if ``ALL`` is missing.

    Spec: Spec 01 R5–R7; OQ-6, OQ-8, OQ-24.
    """
    if ALL_RESIDENTS not in population.labels(Dim.GROUP):
        raise ValueError(f"population needs the all-residents group {ALL_RESIDENTS!r} (R5)")
    estimator = PopulationDemandEstimator()
    demand = estimator.estimated_demand(
        estimator.people_making_requests(population, demand_rate), intensity
    )
    d = demand.to_dataarray()
    excess = d - d.sel({_GROUP: ALL_RESIDENTS})
    excess = excess.transpose(_UNIT, _GROUP, _SERVICE, *([_SAMPLE] if _SAMPLE in d.dims else []))
    values = excess.values if _SAMPLE in excess.dims else excess.values[..., np.newaxis]
    above = values > 1e-9 * np.maximum(1.0, np.abs(values))
    units = excess.coords[_UNIT].values.tolist()
    groups = excess.coords[_GROUP].values.tolist()
    services = excess.coords[_SERVICE].values.tolist()
    found = tuple(
        GroupAboveTotal(
            unit=units[i],
            group=groups[j],
            service=services[k],
            draws=int(above[i, j, k].sum()),
            largest_excess=float(values[i, j, k].max()),
        )
        for i, j, k in zip(*np.nonzero(above.any(axis=-1)), strict=True)
        if groups[j] != ALL_RESIDENTS
    )
    return DemandEstimate(demand=demand, above_total=found)
