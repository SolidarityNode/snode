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
    times_by_mode,
)
from solidaritynode_core.accessibility.weight import gaussian_weight
from solidaritynode_core.model import IndexedValues
from solidaritynode_core.model.notation import Dim

__all__ = [
    "COVERAGE_CATEGORIES",
    "COVERAGE_THRESHOLDS",
    "GAP_RATIO_THRESHOLDS",
    "CoverageCategory",
    "NearestFacility",
    "NearestFacilityDraws",
    "coverage_category",
    "demand_coverage",
    "mode_weights",
    "nearest_facility",
    "nearest_facility_draws",
]

GAP_RATIO_THRESHOLDS = (0.10, 0.30)
"""Provisional gap-ratio thresholds of OQ-7 (decided 2026-12-09): Low below 10 %, Medium from
10 % to 30 %, High above 30 %. Set by the maintainer, to be reviewed with experts."""

COVERAGE_THRESHOLDS = (1 - GAP_RATIO_THRESHOLDS[1], 1 - GAP_RATIO_THRESHOLDS[0])
"""Coverage category limits, the mirror of :data:`GAP_RATIO_THRESHOLDS` (OQ-46 decision 6):
below 70 %, 70–90 %, 90 % and above. They change with the gap thresholds."""

COVERAGE_CATEGORIES = ("below_70", "70_to_90", "at_least_90")
"""Category labels, from the lowest coverage to the highest (OQ-46 decision 6)."""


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
        travel_times: Minutes with dims ``(unit, facility, mode)``, ``inf`` where unreachable,
            and a last ``sample`` dim when they vary by draw (traffic and parking, OQ-53).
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
    modes, times, timed = times_by_mode(travel_times)
    data = travel_times.to_dataarray()
    sizes = {len(_draws(v)) for v in t0.values()} - {1}
    if timed is not None and timed > 1:
        sizes.add(timed)
    if len(sizes) > 1:
        raise ValueError(f"T₀ and travel time draws differ in count: {sorted(sizes)}")
    n = sizes.pop() if sizes else 1
    sampled = n > 1 or timed is not None or any(np.ndim(v) == 1 for v in t0.values())
    n_units, n_facilities = times[modes[0]].shape[:2]

    out = np.empty(
        (n_units, n_facilities, len(groups), len(modes), len(services), n),
        dtype=np.float64,
    )
    for k, service in enumerate(services):
        for j, group in enumerate(groups):
            for m, mode in enumerate(modes):
                cut = np.broadcast_to(_draws(resolve_t0(t0, mode, group, service)), (n,))
                out[:, :, j, m, k, :] = weight(times[mode], cut)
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
class CoverageCategory:
    """The coverage category of one cell from its draws (Spec 01 R14; OQ-46 decisions 5–6).

    Attributes:
        category: The most likely category, one of :data:`COVERAGE_CATEGORIES`: the one that
            holds the most draws; on a tie, the one that holds the median, or else the lowest
            of them (the more cautious reading).
        shares: Share of the draws in each category, in the order of
            :data:`COVERAGE_CATEGORIES`; they sum to 1.
    """

    category: str
    shares: tuple[float, float, float]


def coverage_category(
    draws: npt.ArrayLike, thresholds: tuple[float, float] = COVERAGE_THRESHOLDS
) -> CoverageCategory:
    """Classify the draws of a coverage and pick the most likely category (OQ-46).

    A draw below ``thresholds[0]`` is ``below_70``, from ``thresholds[0]`` up to (not including)
    ``thresholds[1]`` is ``70_to_90``, and ``thresholds[1]`` or above is ``at_least_90``, the
    mirror of the gap states of OQ-7 (a gap ratio of exactly 10 % is Medium, a coverage of
    exactly 90 % is ``at_least_90``; the limits are provisional either way).

    Args:
        draws: Coverage per Monte Carlo draw (unit ``coverage``, a share that may exceed 1);
            at least one finite value.
        thresholds: Lower limits of the middle and top categories.

    Returns:
        The most likely category and the share of draws in each category.

    Raises:
        ValueError: If there is no draw or a draw is not finite.

    Spec: Spec 01 R14, R30; OQ-46, OQ-7.
    """
    values = np.atleast_1d(np.asarray(draws, dtype=np.float64))
    if values.size == 0 or not np.isfinite(values).all():
        raise ValueError("coverage draws must be finite and at least one")
    low, high = thresholds
    counts = np.array(
        [(values < low).sum(), ((values >= low) & (values < high)).sum(), (values >= high).sum()]
    )
    shares = counts / values.size
    best = np.flatnonzero(counts == counts.max())
    median = float(np.median(values))
    holding = 0 if median < low else 1 if median < high else 2
    index = holding if holding in best else int(best[0])
    return CoverageCategory(
        COVERAGE_CATEGORIES[index], (float(shares[0]), float(shares[1]), float(shares[2]))
    )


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


@dataclass(frozen=True)
class NearestFacilityDraws:
    """The nearest facility when travel times vary by draw (Spec 01 R14; OQ-46, OQ-53).

    Car times carry traffic and parking, which are drawn (OQ-53), so the nearest facility can
    change from draw to draw. The facility reported is the one nearest in the most draws, with
    the median and the 5th–95th percentile of its times over all draws (maintainer,
    2026-12-15; R30).

    Attributes:
        facility: Id of the facility nearest in the most draws (ties: the first id).
        share: Share of draws in which it is the nearest, in ``[0, 1]``.
        outward_min: Median, 5th and 95th percentile of its outward minutes.
        return_min: The same for the way back, or ``None`` if there is no way back.
    """

    facility: Hashable
    share: float
    outward_min: tuple[float, float, float]
    return_min: tuple[float, float, float] | None


def _spread(values: npt.NDArray[np.float64]) -> tuple[float, float, float] | None:
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return None
    median, low, high = np.quantile(finite, (0.5, 0.05, 0.95))
    return float(median), float(low), float(high)


def nearest_facility_draws(
    outward: Mapping[Hashable, npt.NDArray[np.float64]],
    back: Mapping[Hashable, npt.NDArray[np.float64]],
) -> NearestFacilityDraws | None:
    """Pick the nearest facility by the outward time in every draw (Spec 01 R14; OQ-46, OQ-53).

    Args:
        outward: Facility id → outward minutes per draw, all of the same length ``n`` (``inf``
            where unreachable). Fixed times are given as ``n`` equal values.
        back: Facility id → minutes on the way back per draw.

    Returns:
        The facility nearest in the most draws, the share of those draws and its times (median
        and 5th–95th percentile), or ``None`` if no facility is reachable in any draw.

    Spec: Spec 01 R14, R30; OQ-46, OQ-53.
    """
    ids = sorted(outward, key=str)
    if not ids:
        return None
    times = np.stack([np.asarray(outward[f], dtype=np.float64) for f in ids])
    reachable = np.isfinite(times).any(axis=0)
    if not reachable.any():
        return None
    # argmin takes the first id on ties, as nearest_facility does.
    first = np.argmin(np.where(np.isfinite(times), times, np.inf), axis=0)[reachable]
    counts = np.bincount(first, minlength=len(ids))
    k = int(np.argmax(counts))
    there = _spread(times[k])
    assert there is not None  # the facility is the nearest in at least one draw
    way_back = back.get(ids[k])
    return NearestFacilityDraws(
        ids[k],
        float(counts[k] / times.shape[1]),
        there,
        None if way_back is None else _spread(np.asarray(way_back, dtype=np.float64)),
    )
