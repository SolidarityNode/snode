"""The effect of a scenario: differences taken draw by draw (ADR 0017, "Differences"; R28; #43).

A scenario run computes the current situation too, on its own draws, so in each draw the two
values differ only by the scenario. The **difference** (with the scenario minus without it) is
taken in every draw and then summarised by its median and interval. In general this median is
not the difference of the two medians.

- **Totals** of the municipality are summed in each draw first; the difference is taken between
  the two totals of the same draw.
- **Shares of draws** (for example of a high service gap) are one number over all draws, so their
  difference is the difference of the two shares, without an interval
  (:func:`difference_of_shares`).
- A cell **changes** when its difference is not 0 in at least one draw, also when the median of
  its differences is 0.

These are generic statistics of model output, not a scientific method.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt

from solidaritynode_core.model.ids import UnitId
from solidaritynode_core.model.registry import CellSamples, ModelResult
from solidaritynode_core.uncertainty.summary import (
    DEFAULT_INTERVAL,
    CellSummary,
    SampleSummary,
    TotalSummary,
    check_interval,
    summarise,
    summarise_result,
    summarise_totals,
)

__all__ = [
    "CHANGE_TOLERANCE",
    "CellEffect",
    "DifferenceSummary",
    "TotalEffect",
    "difference_of_shares",
    "summarise_difference",
    "summarise_effects",
    "summarise_total_effects",
]

CHANGE_TOLERANCE = 1e-9
"""Differences up to this size are 0 (floating-point noise), in the unit of the value."""


@dataclass(frozen=True, slots=True)
class DifferenceSummary:
    """Summary of the draw-by-draw differences of one value.

    Attributes:
        median: Median of the differences, in the unit of the value.
        low: Lower interval bound of the differences, the ``interval[0]`` quantile.
        high: Upper interval bound of the differences, the ``interval[1]`` quantile.
        interval: Quantile levels of ``low`` and ``high``.
        changed_share: Share of draws, 0 to 1, whose difference is not 0
            (:data:`CHANGE_TOLERANCE`).
        n_samples: Number of draws (0 for an exact difference of deterministic values, whose
            ``low`` and ``high`` equal ``median``).
    """

    median: float
    low: float
    high: float
    interval: tuple[float, float]
    changed_share: float
    n_samples: int


@dataclass(frozen=True, slots=True)
class CellEffect:
    """What a scenario does to one cell; both ``None`` where a side has no value.

    Attributes:
        without: Summary of the value without the scenario.
        difference: Summary of the draw-by-draw differences, with the scenario minus without it.
    """

    without: SampleSummary | None
    difference: DifferenceSummary | None


@dataclass(frozen=True, slots=True)
class TotalEffect:
    """What a scenario does to one total (:class:`~.summary.TotalSummary`, with the scenario)."""

    total: TotalSummary
    without: SampleSummary | None
    difference: DifferenceSummary | None


def summarise_difference(
    with_scenario: npt.ArrayLike,
    without: npt.ArrayLike,
    interval: Sequence[float] = DEFAULT_INTERVAL,
) -> DifferenceSummary:
    """Summarise the differences of two values that share their draws (ADR 0017; #43).

    Draw ``i`` of the difference is draw ``i`` of ``with_scenario`` minus draw ``i`` of
    ``without``, so both must come from the same joint draws.

    Args:
        with_scenario: One-dimensional draws with the scenario (any unit).
        without: Draws without it, same unit and length.
        interval: Quantile levels of the interval bounds.

    Returns:
        Median and interval of the differences, and the share of draws that change.

    Raises:
        ValueError: If the lengths differ, or the draws are empty or not finite.
    """
    a = np.asarray(with_scenario, dtype=np.float64)
    b = np.asarray(without, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError("a draw-by-draw difference needs the same draws on both sides")
    differences = a - b
    differences[np.abs(differences) <= CHANGE_TOLERANCE] = 0.0
    s = summarise(differences, interval)
    return DifferenceSummary(
        median=s.median,
        low=s.low,
        high=s.high,
        interval=s.interval,
        changed_share=float(np.count_nonzero(differences) / differences.size),
        n_samples=s.n_samples,
    )


def difference_of_shares(with_scenario: float | None, without: float | None) -> float | None:
    """The difference of two shares of draws or probabilities, 0 to 1 (ADR 0017; #43).

    A share is one number over all draws, so the difference has no interval. ``None`` where a
    side has no value. Differences within :data:`CHANGE_TOLERANCE` are 0.
    """
    if with_scenario is None or without is None:
        return None
    difference = with_scenario - without
    return 0.0 if abs(difference) <= CHANGE_TOLERANCE else difference


def _exact(with_scenario: float, without: float, levels: tuple[float, float]) -> DifferenceSummary:
    d = difference_of_shares(with_scenario, without) or 0.0
    return DifferenceSummary(d, d, d, levels, float(d != 0), 0)


def _current_situation(result: ModelResult) -> ModelResult:
    """``result`` with the samples and values of the current situation in place of its own."""
    if result.without is None:
        raise ValueError("the result has no samples of the current situation")
    return replace(result, samples=result.without, without=None)


def _by_cell(samples: Iterable[CellSamples]) -> dict[tuple[str, ...], npt.NDArray[np.float64]]:
    return {(s.indicator, s.group, s.service, s.time, s.unit): s.values for s in samples}


def summarise_effects(
    result: ModelResult, interval: Sequence[float] = DEFAULT_INTERVAL
) -> tuple[tuple[CellSummary, CellEffect], ...]:
    """Every cell of a scenario run with what the scenario does to it (R28; ADR 0017; #43).

    Args:
        result: Output of a scenario run, with the samples of the current situation on the same
            draws (:attr:`~solidaritynode_core.model.ModelResult.without`).
        interval: Quantile levels of the interval bounds.

    Returns:
        Per cell, in the order of ``result.cells``: its summary with the scenario, as
        :func:`~.summary.summarise_result` gives it, and its :class:`CellEffect`. A deterministic
        cell takes its value without the scenario from ``baseline``.

    Raises:
        ValueError: If the result has no samples of the current situation, or as
            :func:`~.summary.summarise_result`.
    """
    levels = check_interval(interval)
    after = _by_cell(result.samples)
    before = _by_cell(_current_situation(result).samples)
    out = []
    for summary in summarise_result(result, levels):
        cell = summary.cell
        key = (cell.indicator, cell.group, cell.service, cell.time, cell.unit)
        effect = CellEffect(None, None)
        if summary.summary is None:
            pass
        elif key in after:
            values = before.get(key)
            if values is not None and np.all(np.isfinite(values)):
                effect = CellEffect(
                    summarise(values, levels), summarise_difference(after[key], values, levels)
                )
        elif cell.baseline is not None:
            b = cell.baseline
            effect = CellEffect(
                SampleSummary(b, b, b, b, levels, 0), _exact(summary.summary.median, b, levels)
            )
        out.append((summary, effect))
    return tuple(out)


def summarise_total_effects(
    result: ModelResult,
    units: Collection[UnitId],
    interval: Sequence[float] = DEFAULT_INTERVAL,
) -> tuple[TotalEffect, ...]:
    """The totals of a scenario run with what the scenario does to them (Spec 01 §4.5; #43).

    The spatial units are summed in each draw, with and without the scenario; the difference is
    then taken between the two totals of the same draw (ADR 0017).

    Args:
        result: Output of a scenario run, with the samples of the current situation.
        units: Spatial units to add, as in :func:`~.summary.summarise_totals`.
        interval: Quantile levels of the interval bounds.

    Returns:
        One entry per total of :func:`~.summary.summarise_totals`, in the same order. A total
        that is not computable, or of a deterministic indicator, has no effect.

    Raises:
        ValueError: If the result has no samples of the current situation, or as
            :func:`~.summary.summarise_totals`.
    """
    after = _by_cell(result.samples)
    before = _by_cell(_current_situation(result).samples)
    out = []
    for total in summarise_totals(result, units, interval):
        keys = [(total.indicator, total.group, total.service, total.time, u) for u in total.units]
        if total.summary is None or not all(k in after and k in before for k in keys):
            out.append(TotalEffect(total, None, None))
            continue
        with_scenario = np.sum([after[k] for k in keys], axis=0)
        without = np.sum([before[k] for k in keys], axis=0)
        out.append(
            TotalEffect(
                total,
                summarise(without, interval),
                summarise_difference(with_scenario, without, interval),
            )
        )
    return tuple(out)
