"""Summary statistics of Monte Carlo samples (Spec 00 §5; ADR 0017).

Every stored result value is summarised by its **mean**, its **median** and two **quantiles**
that bound its interval (default 5 % and 95 %, a 90 % interval). Uncertainty is never collapsed
to a single number (AGENTS.md invariant 6).

**Totals** across units or groups are computed from the samples: the draws are added sample by
sample, then summarised (:func:`summarise_total`). Medians, means of skewed outputs and interval
bounds are never added, because the median of a sum is not the sum of medians and interval
bounds do not add.

These are generic statistics of model output, not a scientific method.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from solidaritynode_core.model.ids import GroupId, ServiceId, UnitId
from solidaritynode_core.model.registry import CellSamples, ModelResult, ResultCell

__all__ = [
    "DEFAULT_INTERVAL",
    "CellSummary",
    "SampleSummary",
    "TotalSummary",
    "check_interval",
    "summarise",
    "summarise_result",
    "summarise_total",
    "summarise_totals",
]

DEFAULT_INTERVAL: tuple[float, float] = (0.05, 0.95)
"""Default interval quantiles: the 5th and 95th percentiles (a central 90 % interval)."""


@dataclass(frozen=True, slots=True)
class SampleSummary:
    """Summary of the draws of one value.

    Attributes:
        mean: Mean of the draws.
        median: Median of the draws (the central value shown on maps and tables).
        low: Lower interval bound, the ``interval[0]`` quantile.
        high: Upper interval bound, the ``interval[1]`` quantile.
        interval: Quantile levels of ``low`` and ``high`` (for example ``(0.05, 0.95)``).
        n_samples: Number of draws (0 for a deterministic value).
    """

    mean: float
    median: float
    low: float
    high: float
    interval: tuple[float, float]
    n_samples: int


@dataclass(frozen=True, slots=True)
class CellSummary:
    """A :class:`~solidaritynode_core.model.ResultCell` with its full summary.

    ``summary`` is ``None`` when the value is not computable (``cell.value is None``).
    """

    cell: ResultCell
    summary: SampleSummary | None


@dataclass(frozen=True, slots=True)
class TotalSummary:
    """Total of one additive indicator over a set of spatial units, for one group and service.

    Attributes:
        indicator: Indicator id (its unit is the unit of the total).
        group: Population group; groups are never added together (Spec 01 R8).
        service: Service; services are never added together (Spec 01 R4).
        time: Time label.
        units: Spatial units added, sorted.
        missing_units: Units of the set without a value for this cell (not computable), sorted.
        summary: Summary of the draw-by-draw sum; ``None`` when any unit is missing, because a
            total over part of the units is not the total.
    """

    indicator: str
    group: GroupId
    service: ServiceId
    time: str
    units: tuple[UnitId, ...]
    missing_units: tuple[UnitId, ...]
    summary: SampleSummary | None


def check_interval(interval: Sequence[float]) -> tuple[float, float]:
    """Validate interval quantile levels and return them as a pair (Spec 00 §5; ADR 0017).

    Args:
        interval: Two quantile levels ``(low, high)`` with ``0 < low < 0.5 < high < 1``, so the
            interval contains the median.

    Raises:
        ValueError: If the levels are not two numbers in that order.
    """
    if len(interval) != 2:
        raise ValueError(f"interval needs two quantile levels, got {list(interval)}")
    low, high = float(interval[0]), float(interval[1])
    if not 0.0 < low < 0.5 < high < 1.0:
        raise ValueError(
            f"interval quantiles must satisfy 0 < low < 0.5 < high < 1, got {low, high}"
        )
    return low, high


def summarise(values: npt.ArrayLike, interval: Sequence[float] = DEFAULT_INTERVAL) -> SampleSummary:
    """Summarise the draws of one value (Spec 00 §5).

    Args:
        values: One-dimensional draws (any unit; the summary keeps it).
        interval: Quantile levels of the interval bounds.

    Returns:
        Mean, median and the two quantiles (linear interpolation, NumPy's default).

    Raises:
        ValueError: If there are no draws, they are not one-dimensional or not finite.
    """
    levels = check_interval(interval)
    draws = np.asarray(values, dtype=np.float64)
    if draws.ndim != 1 or draws.size == 0:
        raise ValueError("summarise needs a non-empty one-dimensional array of draws")
    if not np.all(np.isfinite(draws)):
        raise ValueError("draws must be finite")
    low, median, high = np.quantile(draws, [levels[0], 0.5, levels[1]])
    return SampleSummary(
        mean=float(draws.mean()),
        median=float(median),
        low=float(low),
        high=float(high),
        interval=levels,
        n_samples=int(draws.size),
    )


def summarise_total(
    samples: Sequence[npt.ArrayLike], interval: Sequence[float] = DEFAULT_INTERVAL
) -> SampleSummary:
    """Summarise a total across units or groups from its parts' samples (Spec 00 §5; ADR 0017).

    Draw ``i`` of the total is the sum of draw ``i`` of every part, so all parts must come from
    the same Monte Carlo run and have the same number of draws, and be the same indicator for
    the same service and period (AGENTS.md core rules). Never add medians or interval bounds
    instead.

    Args:
        samples: Draws of each part, all of the same length.
        interval: Quantile levels of the interval bounds.

    Raises:
        ValueError: If there are no parts or their lengths differ.
    """
    if not samples:
        raise ValueError("summarise_total needs at least one part")
    arrays = [np.asarray(s, dtype=np.float64) for s in samples]
    if len({a.shape for a in arrays}) != 1:
        raise ValueError("all parts must have the same number of draws (one Monte Carlo run)")
    return summarise(np.sum(arrays, axis=0), interval)


def summarise_result(
    result: ModelResult, interval: Sequence[float] = DEFAULT_INTERVAL
) -> tuple[CellSummary, ...]:
    """Summarise every cell of a model result (Spec 00 §5; ADR 0017).

    Sampled indicators are summarised from their samples (the model's own ``value``, ``low`` and
    ``high`` are not used for them). Deterministic indicators have mean = median = low = high =
    the value. A non-deterministic indicator without samples is refused: its median and interval
    levels would be unknown.

    Args:
        result: Model output.
        interval: Quantile levels of the interval bounds.

    Raises:
        ValueError: If a non-deterministic cell has no samples, or a deterministic cell has an
            interval of non-zero width.
    """
    levels = check_interval(interval)
    deterministic = {i.id: i.deterministic for i in result.indicators}
    by_key: dict[tuple[str, str, str, str, str], CellSamples] = {
        (s.unit, s.group, s.service, s.time, s.indicator): s for s in result.samples
    }
    out: list[CellSummary] = []
    for cell in result.cells:
        if cell.value is None:
            out.append(CellSummary(cell, None))
            continue
        key = (cell.unit, cell.group, cell.service, cell.time, cell.indicator)
        sampled = by_key.get(key)
        if sampled is not None:
            out.append(CellSummary(cell, summarise(sampled.values, levels)))
        elif deterministic.get(cell.indicator, False):
            if cell.low not in (None, cell.value) or cell.high not in (None, cell.value):
                raise ValueError(f"deterministic cell {key} has an interval")
            v = cell.value
            out.append(CellSummary(cell, SampleSummary(v, v, v, v, levels, 0)))
        else:
            raise ValueError(f"cell {key} is not deterministic but has no samples")
    return tuple(out)


def summarise_totals(
    result: ModelResult,
    units: Collection[UnitId],
    interval: Sequence[float] = DEFAULT_INTERVAL,
) -> tuple[TotalSummary, ...]:
    """Totals over ``units`` of every additive indicator, per group, service and time.

    Spec 01 §4.5 (municipality totals); ADR 0017. For each indicator declared ``additive`` and
    each ``group × service × time``, draw ``i`` of the total is the sum of draw ``i`` of every
    unit (:func:`summarise_total`), so the interval is that of the sum, not the sum of the
    units' intervals. Deterministic indicators add their values. Groups, services and periods
    are never added together (Spec 01 R4, R8); non-additive indicators (shares, coverages,
    times) have no total.

    Args:
        result: Model output with its joint samples (registry contract).
        units: Spatial units to add, for example the core units of the study area (Spec 01 R1).
        interval: Quantile levels of the interval bounds.

    Returns:
        One :class:`TotalSummary` per additive indicator, group, service and time present in
        ``result`` for any of ``units``, sorted by indicator, group, service and time. When a
        unit has no value for the cell, the total is not computable (``summary`` is ``None``)
        and the unit is listed in ``missing_units``.

    Raises:
        ValueError: If ``units`` is empty, the interval levels are invalid, or a
            non-deterministic indicator has a value without samples.
    """
    levels = check_interval(interval)
    wanted = frozenset(units)
    if not wanted:
        raise ValueError("summarise_totals needs at least one unit")
    specs = {i.id: i for i in result.indicators if i.additive}
    samples: dict[tuple[str, str, str, str, str], CellSamples] = {
        (s.indicator, s.group, s.service, s.time, s.unit): s for s in result.samples
    }
    cells: dict[tuple[str, str, str, str], dict[UnitId, ResultCell]] = {}
    for cell in result.cells:
        if cell.indicator in specs and cell.unit in wanted:
            cell_key = (cell.indicator, str(cell.group), str(cell.service), cell.time)
            cells.setdefault(cell_key, {})[cell.unit] = cell
    out: list[TotalSummary] = []
    for key in sorted(cells):
        indicator, group, service, time = key
        by_unit = cells[key]
        present = sorted(u for u, c in by_unit.items() if c.value is not None)
        missing = tuple(sorted(wanted - set(present)))
        summary: SampleSummary | None = None
        if not missing:
            if specs[indicator].deterministic:
                v = float(sum(by_unit[u].value or 0.0 for u in present))
                summary = SampleSummary(v, v, v, v, levels, 0)
            else:
                parts = []
                for u in present:
                    drawn = samples.get((*key, u))
                    if drawn is None:
                        msg = f"cell {(*key, u)} is not deterministic but has no samples"
                        raise ValueError(msg)
                    parts.append(drawn.values)
                summary = summarise_total(parts, levels)
        out.append(
            TotalSummary(
                indicator=indicator,
                group=GroupId(group),
                service=ServiceId(service),
                time=time,
                units=tuple(UnitId(u) for u in present),
                missing_units=missing,
                summary=summary,
            )
        )
    return tuple(out)
