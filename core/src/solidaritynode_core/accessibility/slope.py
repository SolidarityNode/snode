"""Slope in walking times (Spec 01 R13; OQ-36; Tobler 1993).

Walking times in the data are for flat ground. Slope is a **factor** on the walking time of each
network edge, per direction, applied before the shortest path
(:func:`~solidaritynode_core.accessibility.network.directed_graph`), so every walking time of the
platform follows the same rule and the quickest route may change with the slope. Flat ground
keeps the group's own speed, which acts through ``T₀`` (OQ-36).

A visit needs the way there and the way back, so the walking time that becomes an access weight
is the **mean** of the two (:func:`mean_both_ways`), also for staff who walk to the residents.
The two directional times are kept: the platform shows them, and a mixed trip (#94) uses one.

An edge without a slope counts as flat; :func:`walking_slope_record` counts such edges, so a run
says how much of its network is flat for lack of data.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

import numpy as np
import numpy.typing as npt

from solidaritynode_core.model.entities import TransportMode
from solidaritynode_core.model.study_area import NetworkEdge

__all__ = [
    "SLOPE_FUNCTION",
    "mean_both_ways",
    "slope_factor",
    "slope_may_count_twice",
    "walking_slope_record",
]

SLOPE_FUNCTION = "tobler1993"
"""Name of the slope function, recorded on every run (the key of its source in the references)."""


def slope_factor(slope: float) -> float:
    """Return how many times longer a walk takes on ``slope`` than on flat ground (Tobler 1993).

    ``k(S) = exp(3.5 · (|S + 0.05| − 0.05))``: 1 on flat ground, above 1 uphill, below 1 on a
    gentle descent (least at −5 %) and above 1 again on descents steeper than −10 %.

    Args:
        slope: ``S``, rise over horizontal distance in the direction walked (0.10 is 10 %
            uphill, −0.10 the same road downhill); finite.

    Returns:
        The factor on the walking time, dimensionless, > 0.

    Raises:
        ValueError: If ``slope`` is not finite.

    Spec: Spec 01 R13; OQ-36.
    """
    if not math.isfinite(slope):
        raise ValueError(f"slope must be finite, got {slope!r}")
    return math.exp(3.5 * (abs(slope + 0.05) - 0.05))


def mean_both_ways(outward: npt.ArrayLike, back: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Return the walking time used for access: the mean of the way there and the way back.

    Args:
        outward: Minutes on the way there; ``inf`` where there is no way.
        back: Minutes on the way back, broadcastable with ``outward``.

    Returns:
        Minutes; ``inf`` where one of the two ways does not exist, since a visit needs both.

    Spec: Spec 01 R13; OQ-36 (additions of 2026-12-11 and 2026-12-26).
    """
    there = np.asarray(outward, dtype=np.float64)
    return np.asarray((there + np.asarray(back, dtype=np.float64)) / 2, dtype=np.float64)


def slope_may_count_twice(
    slope_pct: float | None, walk_min: float | None, walk_back_min: float | None
) -> bool:
    """Whether the walking times of an edge may already contain its slope.

    Walking times in the data are for flat ground, so they are the same both ways. An edge with
    a slope **and** different times per direction is reported, since the platform adds the slope.

    Args:
        slope_pct: Slope in %; ``None`` when unknown.
        walk_min: Walking minutes from → to; ``None`` when that way cannot be walked.
        walk_back_min: Walking minutes to → from; ``None`` likewise, or when the data give one
            time for both ways.

    Returns:
        ``True`` when the slope is not zero and both times are given and differ.

    Spec: Spec 01 R13; OQ-36 (2026-12-25).
    """
    return (
        bool(slope_pct)
        and walk_min is not None
        and walk_back_min is not None
        and walk_min != walk_back_min
    )


def walking_slope_record(edges: Iterable[NetworkEdge]) -> dict[str, Any]:
    """Return what a run records about slope: the function and the edges that count as flat.

    Args:
        edges: Network edges.

    Returns:
        ``function`` (:data:`SLOPE_FUNCTION`), ``walking_edges`` (edges that can be walked in at
        least one direction) and ``without_slope`` (those with no slope in the data).

    Spec: Spec 01 R13; OQ-36 (point 5 of 2026-12-11).
    """
    walked = [
        e
        for e in edges
        if e.minutes(TransportMode.WALK) is not None
        or e.minutes(TransportMode.WALK, forward=False) is not None
    ]
    return {
        "function": SLOPE_FUNCTION,
        "walking_edges": len(walked),
        "without_slope": sum(1 for e in walked if e.slope_pct is None),
    }
