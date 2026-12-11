"""Service gap per car-access class and origin, summed to the unit (Spec 01 R21, R22, R13a).

The gap is unmet **expressed** need (OQ-8): ``max(0, D − S)`` for each car-access class at each
demand point (origin, OQ-51). A surplus of one class or one origin never offsets the shortfall of
another: the unit's gap is the sum of the gaps of its origins and classes (OQ-49, OQ-51). The gap
ratio is ``SG / D`` per unit, group and service; with ``D = 0`` it is not computable (NaN).

Results are reported for core units only (R1); buffer units take part in the allocation but have
no result row (OQ-28, KA-6). Groups are never summed, and ``ALL`` is reported as its own lens (R8).
"""

from __future__ import annotations

from collections.abc import Collection, Hashable, Mapping
from dataclasses import dataclass

import numpy as np
import xarray as xr

from solidaritynode_core.model import IndexedValues
from solidaritynode_core.model.notation import Dim

__all__ = ["ServiceGap", "service_gap"]

_UNIT, _GROUP, _CLASS, _SERVICE, _SAMPLE = (
    Dim.UNIT.value,
    Dim.GROUP.value,
    Dim.CAR_ACCESS_CLASS.value,
    Dim.SERVICE.value,
    Dim.SAMPLE.value,
)
_WEEKLY = {"unit": "service units per week", "period": "P1W"}


@dataclass(frozen=True)
class ServiceGap:
    """Demand, supply and gap of the core units (Spec 01 R21, R22).

    Attributes:
        demand_by_class: Estimated demand, dims ``(unit, group, class, service[, sample])``.
        supply_by_class: Supply, same dims.
        gap_by_class: Gap per class, the sum over the unit's origins of ``max(0, D − S)``,
            same dims.
        gap: Group gap, the sum of the class gaps, dims ``(unit, group, service[, sample])``.
        gap_ratio: ``gap / D``, dimensionless, same dims as ``gap``; NaN where ``D = 0``
            (not computable, R21).
    """

    demand_by_class: IndexedValues
    supply_by_class: IndexedValues
    gap_by_class: IndexedValues
    gap: IndexedValues
    gap_ratio: IndexedValues


def _wrap(data: xr.DataArray, name: str, attrs: Mapping[str, str], *dims: str) -> IndexedValues:
    tail = [_SAMPLE] if _SAMPLE in data.dims else []
    data = data.transpose(*dims, *tail).copy()
    data.name = name
    data.attrs = dict(attrs)
    return IndexedValues.from_dataarray(data)


def service_gap(
    demand: IndexedValues,
    supply: IndexedValues,
    *,
    unit_of: Mapping[Hashable, Hashable] | None = None,
    core_units: Collection[Hashable] | None = None,
) -> ServiceGap:
    """Gap per class and origin, summed to the core units (Spec 01 R21, R22, R13a).

    Args:
        demand: Demand per class at each demand point, service units per week, dims
            ``(unit, group, class, service[, sample])`` (:func:`split_by_car_access`).
        supply: Supply from :meth:`TwoStepAllocator.allocate`, same labels; either may have a
            ``sample`` dimension that the other lacks (for example draws of capacity only).
        unit_of: Spatial unit of each demand point (origin); ``None`` when every point is a
            unit (no origins layer, R13a).
        core_units: Units with result rows (``role = core``, R1); ``None`` means all units.

    Returns:
        Demand, supply and gap per class, the group gap and the gap ratio of the core units,
        in the order of ``core_units`` (or of first appearance).

    Raises:
        ValueError: If dims or labels differ, a point has no unit, or a core unit has no point.

    Spec: Spec 01 R21, R22, R13a; OQ-8, OQ-49, OQ-51; KA-2, KA-3, KA-3b, KA-6.
    """
    needed = {Dim.UNIT, Dim.GROUP, Dim.CAR_ACCESS_CLASS, Dim.SERVICE}
    if set(demand.dims) - {Dim.SAMPLE} != needed or set(supply.dims) - {Dim.SAMPLE} != needed:
        raise ValueError("demand and supply need dims (unit, group, class, service[, sample])")
    d = demand.to_dataarray()
    s = supply.to_dataarray().reindex_like(d)
    if bool(s.isnull().any()):
        raise ValueError("demand and supply differ in their labels")

    points = [p for p in d.coords[_UNIT].values.tolist()]
    mapping = {p: p for p in points} if unit_of is None else dict(unit_of)
    if missing := [p for p in points if p not in mapping]:
        raise ValueError(f"demand points without a unit: {missing}")
    units = list(dict.fromkeys(mapping[p] for p in points))
    wanted = units if core_units is None else list(core_units)
    if absent := [u for u in wanted if u not in units]:
        raise ValueError(f"core units without a demand point: {absent}")

    owner = xr.DataArray([mapping[p] for p in points], dims=_UNIT, coords={_UNIT: points})
    gap_points = (d - s).clip(min=0.0)

    def to_units(values: xr.DataArray) -> xr.DataArray:
        summed = values.assign_coords(owner=owner).groupby("owner").sum(dim=_UNIT)
        return summed.rename({"owner": _UNIT}).sel({_UNIT: wanted})

    demand_u, supply_u, gap_u = to_units(d), to_units(s), to_units(gap_points)
    group_gap = gap_u.sum(dim=_CLASS)
    group_demand = demand_u.sum(dim=_CLASS)
    ratio = (group_gap / group_demand.where(group_demand > 0)).astype(np.float64)

    by_class = (_UNIT, _GROUP, _CLASS, _SERVICE)
    attrs = {**_WEEKLY, **dict(demand.attrs)}
    return ServiceGap(
        demand_by_class=_wrap(demand_u, "estimated_demand", attrs, *by_class),
        supply_by_class=_wrap(supply_u, "supply", _WEEKLY, *by_class),
        gap_by_class=_wrap(gap_u, "service_gap_class", _WEEKLY, *by_class),
        gap=_wrap(group_gap, "service_gap", _WEEKLY, _UNIT, _GROUP, _SERVICE),
        gap_ratio=_wrap(ratio, "service_gap_ratio", {"unit": "1"}, _UNIT, _GROUP, _SERVICE),
    )
