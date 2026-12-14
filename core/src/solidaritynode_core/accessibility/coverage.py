"""Demand coverage per mode and the nearest facility (Spec 01 R14; OQ-46).

The accessibility indicator of Paper 1 §5 and §15.1 is the **demand coverage** of a unit
(OQ-46, decided 2026-12-11):

``coverage_{i,s}^{g,m} = Σ_f R_{f,s} · w_if^{g,m}``

where ``R_{f,s}`` is the ratio of the all-residents competition step of the run (R19) and
``w_if^{g,m}`` the access weight of group ``g`` by mode ``m`` alone (R9). In words: if everyone
in the unit travelled by this mode, the share of their demand that could be covered; above 1
means spare capacity. For staff-travel services there is one coverage, with the staff's
fastest mode (R12): the caller passes the staff weight, which is the same for every group.

Next to it, as an explanation, the travel time to the nearest facility offering the service
(:func:`nearest_facility`). Several origins per unit (OQ-51, #194) are averaged by the caller,
weighted by population, once packages carry them.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import xarray as xr

from solidaritynode_core.accessibility.classes import (
    T0Key,
    WeightFunction,
    _draws,
    resolve_t0,
)
from solidaritynode_core.accessibility.weight import gaussian_weight
from solidaritynode_core.model import IndexedValues, TransportMode
from solidaritynode_core.model.notation import Dim

__all__ = ["NearestFacility", "demand_coverage", "mode_weights", "nearest_facility"]


def mode_weights(
    travel_times: IndexedValues,
    *,
    groups: Sequence[Hashable],
    services: Sequence[Hashable],
    t0: Mapping[T0Key, npt.ArrayLike],
    weight: WeightFunction = gaussian_weight,
) -> IndexedValues:
    """Access weights of residents per mode, before the car-access classes (Spec 01 R9, R14).

    Each mode's weight uses the residents' ``T₀`` of the cell (the most specific row, R9), as
    in :func:`~solidaritynode_core.accessibility.access_weights`, but the modes are kept apart
    instead of combined into classes (R11): the demand coverage is mapped per mode (OQ-46).
    Only for services that residents travel to; staff-travel services use the staff weight.

    Args:
        travel_times: Minutes with dims ``(unit, facility, mode)``, ``inf`` where unreachable.
        groups: Group labels, including ``ALL`` when needed.
        services: Labels of services that residents travel to.
        t0: Residents' ``T₀`` by key, in minutes: a number or a 1-D array of draws.
        weight: The weight form (Gaussian baseline, R9; plain cut-off for sensitivity, R10).

    Returns:
        Dimensionless weights with dims ``(unit, facility, group, mode, service)``, plus a last
        ``sample`` dim when any ``T₀`` has draws (all with the same count).

    Raises:
        ValueError: On wrong dims of ``travel_times`` or ``T₀`` draws of different counts.
        MissingT0Error: If a cell has no ``T₀`` row.

    Spec: Spec 01 R9, R14; OQ-3, OQ-46.
    """
    if set(travel_times.dims) != {Dim.UNIT, Dim.FACILITY, Dim.MODE}:
        raise ValueError("travel times need dims (unit, facility, mode)")
    data = travel_times.to_dataarray().transpose(Dim.UNIT.value, Dim.FACILITY.value, Dim.MODE.value)
    modes = [TransportMode(str(m)) for m in data.coords[Dim.MODE.value].values]
    sizes = {len(_draws(v)) for v in t0.values()} - {1}
    if len(sizes) > 1:
        raise ValueError(f"T₀ draws differ in count: {sorted(sizes)}")
    n = sizes.pop() if sizes else 1
    sampled = n > 1 or any(np.ndim(v) == 1 for v in t0.values())
    times = np.asarray(data.values, dtype=np.float64)

    out = np.empty(
        (times.shape[0], times.shape[1], len(groups), len(modes), len(services), n),
        dtype=np.float64,
    )
    for k, service in enumerate(services):
        for j, group in enumerate(groups):
            for m, mode in enumerate(modes):
                cut = np.broadcast_to(_draws(resolve_t0(t0, mode, group, service)), (n,))
                out[:, :, j, m, k, :] = weight(times[:, :, m, np.newaxis], cut)
    coords: dict[Dim, Sequence[Hashable]] = {
        Dim.UNIT: list(data.coords[Dim.UNIT.value].values),
        Dim.FACILITY: list(data.coords[Dim.FACILITY.value].values),
        Dim.GROUP: list(groups),
        Dim.MODE: [m.value for m in modes],
        Dim.SERVICE: list(services),
    }
    if sampled:
        coords[Dim.SAMPLE] = list(range(n))
    return IndexedValues(
        out if sampled else out[..., 0], coords, name="mode_weight", attrs={"unit": "1"}
    )


def demand_coverage(ratio: IndexedValues, weights: IndexedValues) -> IndexedValues:
    """Demand coverage ``Σ_f R_{f,s} · w_if`` of each unit (Spec 01 R14; OQ-46).

    Args:
        ratio: ``R_{f,s}`` of the all-residents competition step (R19,
            :class:`~solidaritynode_core.capacity.TwoStepAllocator`), service units per unit
            of weighted demand, dims ``(facility, service[, sample])``.
        weights: Access weights with dims ``facility`` and ``service`` and any others (for
            example ``unit``, ``group``, ``mode``, ``sample``): per mode (:func:`mode_weights`)
            or the staff weight (R12).

    Returns:
        The share of demand that could be covered, dims of ``weights`` without ``facility``;
        unit ``coverage``: a share of the demand, where above 1 means spare capacity.
        Several origins are not averaged here.

    Raises:
        ValueError: If either input lacks ``facility`` or ``service``, or their labels differ.

    Spec: Spec 01 R14, R19; OQ-46.
    """
    for values, what in ((ratio, "ratio"), (weights, "weights")):
        if not {Dim.FACILITY, Dim.SERVICE} <= set(values.dims):
            raise ValueError(f"{what} needs dims facility and service")
    for dim in (Dim.FACILITY, Dim.SERVICE):
        if set(ratio.labels(dim)) != set(weights.labels(dim)):
            raise ValueError(f"ratio and weights differ in their {dim.value} labels")
    r = ratio.to_dataarray()
    w = weights.to_dataarray()
    covered: xr.DataArray = (r * w).sum(dim=Dim.FACILITY.value)
    tail = [Dim.SAMPLE.value] if Dim.SAMPLE.value in covered.dims else []
    head = [d for d in w.dims if d not in (Dim.FACILITY.value, Dim.SAMPLE.value)]
    covered = covered.transpose(*head, *tail)
    covered.name = "demand_coverage"
    covered.attrs = {"unit": "coverage", "period": "P1W"}
    return IndexedValues.from_dataarray(covered)


@dataclass(frozen=True)
class NearestFacility:
    """The nearest facility offering a service, for one unit and mode (Spec 01 R14; OQ-46).

    Attributes:
        facility: Id of the facility with the shortest outward time (ties: the first id).
        outward_min: Minutes on the way there: unit → facility for services residents travel
            to, facility → unit for staff-travel services (R12).
        return_min: Minutes on the way back along the reverse direction, which differs with
            one-way streets and slope (OQ-36); ``inf`` if there is no way back.
    """

    facility: Hashable
    outward_min: float
    return_min: float


def nearest_facility(
    outward: Mapping[Hashable, float],
    back: Mapping[Hashable, float],
) -> NearestFacility | None:
    """Pick the nearest facility by the outward time (Spec 01 R14; OQ-46 decision 2).

    Args:
        outward: Facility id → outward minutes of the facilities offering the service (``inf``
            or missing where unreachable).
        back: Facility id → minutes on the way back.

    Returns:
        The nearest facility and both times, or ``None`` if no facility is reachable.

    Spec: Spec 01 R14; OQ-46, OQ-36.
    """
    reachable = sorted(
        (minutes, str(f), f) for f, minutes in outward.items() if np.isfinite(minutes)
    )
    if not reachable:
        return None
    minutes, _, facility = reachable[0]
    return NearestFacility(facility, float(minutes), float(back.get(facility, np.inf)))
