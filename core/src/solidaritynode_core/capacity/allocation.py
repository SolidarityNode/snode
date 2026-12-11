"""2SFCA allocation of functional capacity to demand points (Spec 01 §4.5, R19, R20; OQ-2).

Two steps (Spec 01 R19; OQ-2, OQ-6):

1. For each facility ``f`` and service ``s``, the ratio ``R_{f,s}`` is the functional capacity
   divided by the access-weighted demand of **all residents** of **all package units** (core
   and buffer, R1), summed over the two car-access classes:
   ``R_{f,s} = C_{f,s} / Σ_i Σ_κ D_{i,s}^{all,κ} · w_{if}^{all,κ}``.
2. Each demand point, group and class receives ``Σ_f R_{f,s} · D_{i,g,s}^κ · w_{if}^{g,κ}``.

The demand points are the origins of the units (R13a, OQ-51); without an origins layer there is
one point per unit, labelled with the unit id. The same ``w`` is used in both steps (OQ-3). A
facility that no demand reaches allocates nothing and is reported (R20). Supply is never
redistributed after a capacity loss (OQ-2).

Arrays are combined by dimension name with :mod:`xarray`, so a ``sample`` dimension in any input
(Monte Carlo draws, R23) is carried to the outputs.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass

import numpy as np
import xarray as xr

from solidaritynode_core.model import IndexedValues
from solidaritynode_core.model.notation import Dim

__all__ = ["ALL_RESIDENTS", "Allocation", "TwoStepAllocator", "split_by_car_access"]

ALL_RESIDENTS = "ALL"
"""Group label of the all-residents lens (ADR 0021), which competes for capacity (OQ-6)."""

_UNIT, _FAC, _GROUP, _CLASS, _SERVICE, _SAMPLE = (
    Dim.UNIT.value,
    Dim.FACILITY.value,
    Dim.GROUP.value,
    Dim.CAR_ACCESS_CLASS.value,
    Dim.SERVICE.value,
    Dim.SAMPLE.value,
)
_WEEKLY = {"unit": "service units per week", "period": "P1W"}


def _order(data: xr.DataArray, *dims: str) -> xr.DataArray:
    """Put ``dims`` first, in that order, and ``sample`` last when present."""
    tail = [_SAMPLE] if _SAMPLE in data.dims else []
    return data.transpose(*dims, *tail)


def _wrap(data: xr.DataArray, name: str, attrs: dict[str, str]) -> IndexedValues:
    data = data.copy()
    data.name = name
    data.attrs = dict(attrs)
    return IndexedValues.from_dataarray(data)


def _check_dims(values: IndexedValues, allowed: set[Dim], required: set[Dim], what: str) -> None:
    dims = set(values.dims)
    if not required <= dims or not dims <= allowed | {Dim.SAMPLE}:
        need = ", ".join(sorted(d.value for d in required))
        raise ValueError(f"{what} needs dims ({need}) and optionally sample, got {values.dims}")


def split_by_car_access(demand: IndexedValues, car_access_share: IndexedValues) -> IndexedValues:
    """Split demand into the two car-access classes (Spec 01 R11, R22; OQ-5).

    ``D^car = D · a`` and ``D^no_car = D · (1 − a)``, where ``a`` is the group's share with
    access to a car (``ā`` for all residents).

    Args:
        demand: Estimated demand in service units per week, dims ``(unit, group, service)``
            and optionally ``sample``; ``unit`` may hold demand points (origins, R13a).
        car_access_share: Shares in ``[0, 1]``, dims ``(group)`` plus optionally ``unit`` and
            ``sample``; broadcast against ``demand``.

    Returns:
        Demand per class, dims ``(unit, group, class, service[, sample])``, same unit of
        measure.

    Raises:
        ValueError: On wrong dimensions or a share outside ``[0, 1]``.

    Spec: Spec 01 R11, R22; KA-3.
    """
    _check_dims(
        demand, {Dim.UNIT, Dim.GROUP, Dim.SERVICE}, {Dim.UNIT, Dim.GROUP, Dim.SERVICE}, "demand"
    )
    _check_dims(car_access_share, {Dim.UNIT, Dim.GROUP}, {Dim.GROUP}, "car access share")
    a = car_access_share.to_dataarray()
    if not bool(((a >= 0) & (a <= 1)).all()):
        raise ValueError("car access shares must lie in [0, 1]")
    d = demand.to_dataarray()
    split = xr.concat([d * a, d * (1 - a)], dim=xr.DataArray(["car", "no_car"], dims=_CLASS))
    return _wrap(
        _order(split, _UNIT, _GROUP, _CLASS, _SERVICE), "estimated_demand_class", dict(demand.attrs)
    )


@dataclass(frozen=True)
class Allocation:
    """Result of a 2SFCA allocation (Spec 01 R19, R20).

    Attributes:
        ratio: ``R_{f,s}``, service units per unit of weighted demand, dims
            ``(facility, service[, sample])``; 0 where no demand reaches the facility.
        supply: Supply per demand point, group and class, service units per week, dims
            ``(unit, group, class, service[, sample])``.
        unreached: ``(facility, service)`` pairs with capacity that no demand reaches in at
            least one draw; they allocate nothing (R20).
    """

    ratio: IndexedValues
    supply: IndexedValues
    unreached: tuple[tuple[Hashable, Hashable], ...]


class TwoStepAllocator:
    """2SFCA with all-residents competition, the baseline allocator (Spec 01 R19; OQ-2, OQ-6).

    Implements :class:`~solidaritynode_core.capacity.CapacityAllocator`. Alternatives (3SFCA,
    N-2a; constrained allocation, N-2b) are not implemented.
    """

    def allocate(
        self,
        functional_capacity: IndexedValues,
        demand: IndexedValues,
        access_weights: IndexedValues,
    ) -> Allocation:
        """Allocate functional capacity to demand points, groups and classes.

        Args:
            functional_capacity: Service units per week, dims ``(facility, service[, sample])``.
            demand: Demand per class (:func:`split_by_car_access`), dims
                ``(unit, group, class, service[, sample])`` over **all** package demand points,
                core and buffer, and including the group ``ALL`` (all residents).
            access_weights: Class weights ``w`` (Spec 01 R11, R12;
                :func:`~solidaritynode_core.accessibility.access_weights`), dims
                ``(unit, facility, group, class, service[, sample])``, with the same demand
                points and groups as ``demand``.

        Returns:
            The ratio per facility and service, the supply per point, group and class, and
            the facilities no demand reaches.

        Raises:
            ValueError: On wrong dimensions, missing ``ALL`` group, labels that differ, or
                negative capacity or demand.

        Spec: Spec 01 R19, R20; KA-2, KA-3, KA-3b.
        """
        _check_dims(
            functional_capacity,
            {Dim.FACILITY, Dim.SERVICE},
            {Dim.FACILITY, Dim.SERVICE},
            "capacity",
        )
        point_dims = {Dim.UNIT, Dim.GROUP, Dim.CAR_ACCESS_CLASS, Dim.SERVICE}
        _check_dims(demand, point_dims, point_dims, "demand")
        _check_dims(
            access_weights, point_dims | {Dim.FACILITY}, point_dims | {Dim.FACILITY}, "weights"
        )
        for dim in (Dim.UNIT, Dim.GROUP, Dim.CAR_ACCESS_CLASS, Dim.SERVICE):
            if set(demand.labels(dim)) != set(access_weights.labels(dim)):
                raise ValueError(f"demand and weights differ in their {dim.value} labels")
        for dim in (Dim.FACILITY, Dim.SERVICE):
            if set(functional_capacity.labels(dim)) != set(access_weights.labels(dim)):
                raise ValueError(f"capacity and weights differ in their {dim.value} labels")
        if ALL_RESIDENTS not in demand.labels(Dim.GROUP):
            raise ValueError(f"demand needs the all-residents group {ALL_RESIDENTS!r} (OQ-6)")

        c = functional_capacity.to_dataarray()
        d = demand.to_dataarray()
        w = access_weights.to_dataarray()
        if bool((c < 0).any()) or bool((d < 0).any()):
            raise ValueError("capacity and demand must not be negative")

        # Step 1: all residents of all package points compete (R19, OQ-6).
        everyone = {_GROUP: ALL_RESIDENTS}
        denominator = (d.sel(everyone) * w.sel(everyone)).sum(dim=[_UNIT, _CLASS])
        reached = denominator > 0
        ratio = (c / denominator.where(reached, 1.0)).where(reached, 0.0)

        # Step 2: each point, group and class gets R times its own weighted demand.
        supply = (ratio * d * w).sum(dim=_FAC)

        unreached_pairs = (~reached) & (c > 0)
        if _SAMPLE in unreached_pairs.dims:
            unreached_pairs = unreached_pairs.any(dim=_SAMPLE)
        unreached_pairs = _order(unreached_pairs, _FAC, _SERVICE)
        facilities = unreached_pairs.coords[_FAC].values
        services = unreached_pairs.coords[_SERVICE].values
        unreached = tuple(
            (facilities[i].item(), services[j].item())
            for i, j in zip(*np.nonzero(unreached_pairs.values), strict=True)
        )
        return Allocation(
            ratio=_wrap(
                _order(ratio, _FAC, _SERVICE),
                "competition_ratio",
                {"unit": "service units per unit of weighted demand", "period": "P1W"},
            ),
            supply=_wrap(_order(supply, _UNIT, _GROUP, _CLASS, _SERVICE), "supply", _WEEKLY),
            unreached=unreached,
        )
