"""Why the service gap is high: explanations counted in the Monte Carlo draws (Spec 01 §4.4, R26).

The gap and its four causes are known in every draw, so Paper 1 counts and learns no network
(OQ-4, OQ-50, amended 2026-12-26). Per group (and the all-residents lens) and service, on the
draws of all core units:

- **States** (OQ-7, ADR 0005): the gap by the provisional gap-ratio thresholds (Low < 10 % ≤
  Medium ≤ 30 % < High); every cause in terciles of its draws over all core units. A draw with
  zero demand has no state and is left out.
- **Explanation** (:func:`explain`): among the draws in a gap state, how often each cause is in
  each state, for a unit in its own draws and for the area in the draws of all core units.
- **Statements** of a unit (:func:`state_causes`): its standing difficulties, and what a high gap
  depends on, with the measure of every cause and the limits of :class:`StatementLimits`.

An explanation says what goes together with a high gap, not what causes it, and never gives a
second gap figure.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt

from solidaritynode_core.accessibility import GAP_RATIO_THRESHOLDS

__all__ = [
    "ADVERSE",
    "CAUSES",
    "CAUSE_STATES",
    "GAP_STATE",
    "GAP_STATES",
    "STATEMENT_LIMITS",
    "CauseDraws",
    "StatementLimits",
    "explain",
    "gap_states",
    "named_dependence",
    "separation",
    "state_causes",
    "tercile_states",
]

GAP_STATE = "gap_state"
"""Name of the gap state among the states of a :class:`CauseDraws`."""
GAP_STATES = ("Low", "Medium", "High")
"""States of the service gap (OQ-7)."""
CAUSE_STATES = ("low", "medium", "high")
"""States of every cause: terciles of its draws (OQ-7, ADR 0005)."""
CAUSES = ("demand", "access_no_car", "access_car", "capacity_in_reach")
"""The causes of the service gap, in reading order: access before capacity in reach (OQ-50)."""
ADVERSE: Mapping[str, str] = {
    "demand": "high",
    "access_no_car": "low",
    "access_car": "low",
    "capacity_in_reach": "low",
}
"""The adverse state of each cause (OQ-50): high demand, low access or capacity in reach."""
_NO_STATE = -1
_HIGH = GAP_STATES.index("High")


@dataclass(frozen=True)
class StatementLimits:
    """Limits of the two statements about a unit (OQ-50, amendments of 2026-12-26).

    Attributes:
        version: Recorded with every run, so a change of a limit never mixes results.
        standing_share: Smallest share of all the unit's draws in which the adverse state of a
            standing difficulty holds (provisional, to be judged by experts).
        dependence_points: Smallest :func:`separation` of the cause a high gap depends on.
        capacity_lead_points: Capacity in reach is named only if it is at least this many points
            above every access that reaches ``dependence_points``.
    """

    version: str = "2026-12-26"
    standing_share: float = 0.90
    dependence_points: float = 18.0
    capacity_lead_points: float = 5.0


STATEMENT_LIMITS = StatementLimits()
"""The limits in force (OQ-50)."""


def gap_states(
    ratio: npt.ArrayLike, thresholds: tuple[float, float] = GAP_RATIO_THRESHOLDS
) -> npt.NDArray[np.int64]:
    """Gap state of each draw: 0 Low, 1 Medium, 2 High, -1 none (OQ-7; ADR 0005).

    Args:
        ratio: Gap ratios (share of demand unmet); ``nan`` where demand is zero.
        thresholds: ``(low, high)``: Low below ``low``, High above ``high``, Medium between,
            both ends included in Medium.

    Returns:
        State indices, same shape; ``-1`` where the ratio is not finite (zero demand, no state).

    Spec: Spec 01 §4.4, R25; OQ-7.
    """
    r = np.asarray(ratio, dtype=np.float64)
    out = np.where(r < thresholds[0], 0, np.where(r > thresholds[1], 2, 1)).astype(np.int64)
    out[~np.isfinite(r)] = _NO_STATE
    return out


def tercile_states(
    values: npt.ArrayLike, valid: npt.ArrayLike | None = None
) -> tuple[npt.NDArray[np.int64], tuple[float, float]]:
    """Tercile state of each value: 0 low, 1 medium, 2 high (OQ-7; ADR 0005).

    The cut points are the 1/3 and 2/3 quantiles of the valid values. A value at or below the
    first is low, above the second is high, otherwise medium; tied values share a state.

    Args:
        values: Draws of one cause over all core units (one group and service).
        valid: Which values count (draws with a gap state); all by default. Invalid values get
            ``-1``.

    Returns:
        State indices (same shape) and the two cut points.

    Spec: Spec 01 §4.4, R26; OQ-7 (option 3, on the draws).
    """
    x = np.asarray(values, dtype=np.float64)
    ok = np.ones(x.shape, dtype=bool) if valid is None else np.asarray(valid, dtype=bool)
    if not ok.any():
        return np.full(x.shape, _NO_STATE, dtype=np.int64), (float("nan"), float("nan"))
    q1, q2 = (float(q) for q in np.quantile(x[ok], [1 / 3, 2 / 3]))
    out = np.where(x <= q1, 0, np.where(x > q2, 2, 1)).astype(np.int64)
    out[~ok] = _NO_STATE
    return out, (q1, q2)


@dataclass(frozen=True)
class CauseDraws:
    """The causes and the gap of one group and service, per core unit and draw (Spec 01 R26).

    Attributes:
        units: Core units, in row order.
        values: Per cause, values with shape ``(units, draws)`` (demand in service units per
            week, access as sums of class weights, capacity in reach in service units per week).
        gap_ratio: Gap ratio, shape ``(units, draws)``; ``nan`` where demand is zero.
    """

    units: tuple[str, ...]
    values: Mapping[str, npt.NDArray[np.float64]]
    gap_ratio: npt.NDArray[np.float64]

    def __post_init__(self) -> None:
        """Check that every cause has one row per unit and the same draws as the gap ratio."""
        shape = (len(self.units), self.gap_ratio.shape[-1])
        if self.gap_ratio.shape != shape:
            raise ValueError(f"gap ratio: shape {self.gap_ratio.shape}, expected {shape}")
        for name in CAUSES:
            if self.values[name].shape != shape:
                raise ValueError(f"{name}: shape {self.values[name].shape}, expected {shape}")

    def states(self) -> tuple[dict[str, npt.NDArray[np.int64]], dict[str, tuple[float, float]]]:
        """States of the gap and of every cause per unit and draw, and the terciles per cause."""
        gap = gap_states(self.gap_ratio)
        valid = gap != _NO_STATE
        states: dict[str, npt.NDArray[np.int64]] = {GAP_STATE: gap}
        cuts: dict[str, tuple[float, float]] = {}
        for cause in CAUSES:
            states[cause], cuts[cause] = tercile_states(self.values[cause], valid)
        return states, cuts


def explain(units: tuple[str, ...], states: Mapping[str, npt.ArrayLike]) -> list[dict[str, Any]]:
    """Explanation rows per unit, gap state, cause and cause state, all counted in the draws.

    Args:
        units: Core units, in the row order of ``states``.
        states: State indices of the gap (:data:`GAP_STATE`) and of every cause, with shape
            ``(units, draws)``; ``-1`` for a draw without a state (:meth:`CauseDraws.states`).

    Returns:
        One row per core unit, gap state that occurs in its draws, cause and cause state, with
        shares between 0 and 1. ``draws`` and ``gap_state_share``: the unit's draws in the gap
        state and their share of all its draws; ``unit`` and ``unit_all``: the share of the cause
        state among those draws and among all the unit's draws. ``area_draws``,
        ``area_gap_state_share``, ``area`` and ``area_all``: the same over the draws of all core
        units. ``adverse`` marks the adverse state of the cause (:data:`ADVERSE`). A unit or a
        gap state without draws gives no row.

    Spec: Spec 01 §2 (point 10), §4.4, §4.5, R26; OQ-4, OQ-50 (amendments of 2026-12-26).
    """
    gap = np.asarray(states[GAP_STATE], dtype=np.int64)
    by_cause = {c: np.asarray(states[c], dtype=np.int64) for c in CAUSES}

    def shares(cause: str, chosen: npt.NDArray[np.bool_]) -> list[float]:
        """Share of each state of ``cause`` among the chosen (unit, draw) pairs."""
        counts = np.bincount(by_cause[cause][chosen], minlength=len(CAUSE_STATES))
        return [float(n / chosen.sum()) for n in counts]

    has_state = gap != _NO_STATE
    if not has_state.any():
        return []
    area_all = {c: shares(c, has_state) for c in CAUSES}
    area = {
        g: {c: shares(c, gap == g) for c in CAUSES}
        for g in range(len(GAP_STATES))
        if (gap == g).any()
    }
    rows: list[dict[str, Any]] = []
    for u, unit in enumerate(units):
        own = np.zeros(gap.shape, dtype=bool)
        own[u] = has_state[u]
        if not own.any():
            continue
        unit_all = {c: shares(c, own) for c in CAUSES}
        for g, gap_state in enumerate(GAP_STATES):
            chosen = own & (gap == g)
            n = int(chosen.sum())
            if n == 0:
                continue
            for cause in CAUSES:
                unit_shares = shares(cause, chosen)
                for i, cause_state in enumerate(CAUSE_STATES):
                    rows.append(
                        {
                            "unit_id": unit,
                            "gap_state": gap_state,
                            "gap_state_share": n / int(own.sum()),
                            "draws": n,
                            "cause": cause,
                            "cause_state": cause_state,
                            "adverse": ADVERSE[cause] == cause_state,
                            "unit": unit_shares[i],
                            "unit_all": unit_all[cause][i],
                            "area_gap_state_share": float(np.mean(gap[has_state] == g)),
                            "area_draws": int((gap == g).sum()),
                            "area": area[g][cause][i],
                            "area_all": area_all[cause][i],
                        }
                    )
    return rows


def separation(values: npt.ArrayLike, high: npt.ArrayLike) -> float:
    """How well a cause's values separate the High draws from the others, in points (0 to 50).

    The probability that a High draw has a larger value than another draw, with ties counting
    half, minus 50 %, without its sign: 0 means no difference, 50 complete separation. Without
    its sign, because a high gap can also go with **high** access, when more people compete for
    the same facilities (OQ-50, last amendment).

    Args:
        values: The cause's value in each of the unit's draws with a gap state.
        high: Whether the service gap is High in the same draw; some must be and some not.

    Returns:
        The measure in points. Values that differ only by rounding are ties: a cause that does
        not vary gives 0.

    Raises:
        ValueError: If every draw is High or none is.

    Spec: Spec 01 R26; OQ-50 (amendment of 2026-12-26 after step 1, point 1).
    """
    x = np.asarray(values, dtype=np.float64)
    is_high = np.asarray(high, dtype=bool)
    if is_high.all() or not is_high.any():
        raise ValueError("the measure needs draws with a High service gap and others")
    if np.ptp(x) <= 1e-9 * np.abs(x).max():
        return 0.0
    others = np.sort(x[~is_high])
    below = np.searchsorted(others, x[is_high], side="left")
    not_above = np.searchsorted(others, x[is_high], side="right")
    larger = int(below.sum() + not_above.sum()) / (2 * len(others) * int(is_high.sum()))
    # Rounded, so that a value exactly at a limit is not decided by floating point.
    return round(abs(100 * larger - 50), 6)


def named_dependence(
    points: Mapping[str, float], limits: StatementLimits = STATEMENT_LIMITS
) -> str | None:
    """The cause a high gap depends on, or ``None`` when none reaches the limit.

    The cause with the largest measure, if it reaches ``limits.dependence_points``. Capacity in
    reach gives way to the clearest access that reaches the limit, unless it is at least
    ``limits.capacity_lead_points`` above it: access comes first in the relations of OQ-50 and
    the two move together. On a tie the first in the order of :data:`CAUSES`, so where the staff
    travel and both accesses are equal (R12) the one without a car is given.

    Args:
        points: Per cause, its :func:`separation` in points.
        limits: The limits in points.

    Spec: Spec 01 R26; OQ-50 (amendment of 2026-12-26 after step 1, points 2 and 3).
    """
    named = max(CAUSES, key=lambda c: points[c])
    if named == "capacity_in_reach":
        access = max(("access_no_car", "access_car"), key=lambda c: points[c])
        lead = round(points[named] - points[access], 6)
        if points[access] >= limits.dependence_points and lead < limits.capacity_lead_points:
            named = access
    return named if points[named] >= limits.dependence_points else None


def state_causes(
    draws: CauseDraws,
    states: Mapping[str, npt.ArrayLike],
    limits: StatementLimits = STATEMENT_LIMITS,
) -> list[dict[str, Any]]:
    """The two statements about each unit, one row per unit and cause, with their measures.

    Args:
        draws: Values of the causes per core unit and draw.
        states: Their states (:meth:`CauseDraws.states`).
        limits: The limits of the statements.

    Returns:
        Per core unit with demand and cause: ``draws`` and ``high_draws`` (the unit's draws with
        a gap state, and those with a High gap); ``adverse_share``, the share of all the unit's
        draws in which the cause is in its ``adverse_state``, and ``standing_difficulty``, whether
        it reaches the limit; ``separation``, the measure of :func:`separation` in points, and
        ``depends_on``, whether this is the cause a high gap depends on. When every draw is High,
        or none is, ``separation`` is ``None`` and no cause is named.

    Spec: Spec 01 R26; OQ-50 (last two amendments of 2026-12-26).
    """
    gap = np.asarray(states[GAP_STATE], dtype=np.int64)
    rows: list[dict[str, Any]] = []
    for u, unit in enumerate(draws.units):
        used = gap[u] != _NO_STATE
        if not used.any():
            continue
        high = gap[u][used] == _HIGH
        points: dict[str, float] = {}
        named = None
        if high.any() and not high.all():
            points = {c: separation(draws.values[c][u][used], high) for c in CAUSES}
            named = named_dependence(points, limits)
        for cause in CAUSES:
            adverse = CAUSE_STATES.index(ADVERSE[cause])
            share = float(np.mean(np.asarray(states[cause], dtype=np.int64)[u][used] == adverse))
            rows.append(
                {
                    "unit_id": unit,
                    "draws": int(used.sum()),
                    "high_draws": int(high.sum()),
                    "cause": cause,
                    "adverse_state": ADVERSE[cause],
                    "adverse_share": share,
                    "standing_difficulty": share >= limits.standing_share,
                    "separation": points.get(cause),
                    "depends_on": cause == named,
                }
            )
    return rows
