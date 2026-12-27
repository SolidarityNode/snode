"""The what-if guide of the area, computed from the Monte Carlo draws (Spec 01 R26; OQ-61).

How likely each state of the service gap would be if **only one** cause were set to another
state: ``P(gap state | do(cause = state))``. The causes move together (high capacity in reach goes
with good access), so draws are compared only where the causes of :data:`HELD_EQUAL` are equal.
Which causes these are follows from the relations of OQ-50, a stated and provisional assumption.

The guide is for the whole area and gives probabilities only. It points to a scenario, which
computes the change in service units with the full model; it is never a result of its own.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import numpy.typing as npt

from solidaritynode_core.service_gap.explanation import (
    CAUSE_STATES,
    CAUSES,
    GAP_STATE,
    GAP_STATES,
)

__all__ = ["HELD_EQUAL", "LEFT_OUT_LIMIT", "STAFF_TRAVEL", "what_if"]

HELD_EQUAL: Mapping[str, tuple[str, ...]] = {
    "demand": ("access_no_car", "access_car"),
    "access_no_car": (),
    "access_car": ("access_no_car",),
    "capacity_in_reach": ("access_no_car", "access_car"),
}
"""Per cause that is set, the causes held equal (Spec 01 §4.4; OQ-61, last amendment, point 2)."""
LEFT_OUT_LIMIT = 0.05
"""Above this share left out, an answer is marked as not accurate (OQ-61, provisional)."""
STAFF_TRAVEL = "staff_travel"
"""Reason why access with a car cannot be set alone: where the staff travel, access with and
without a car are the same staff weight (R12), so no draw separates them (OQ-61)."""


def what_if(states: Mapping[str, npt.ArrayLike], *, staff_travel: bool) -> list[dict[str, Any]]:
    """The probability of each gap state if one cause were set, for one group and service.

    ``P(gap | do(cause = x)) = Σ_z P(z) · P(gap | cause = x, z)``, where ``z`` are the states of
    the causes held equal (:data:`HELD_EQUAL`) and ``P(z)`` their share among all draws. A ``z``
    without any draw where the cause is in state ``x`` is left out and the remaining shares are
    scaled to 1.

    Args:
        states: State indices of the gap (:data:`GAP_STATE`) and of every cause for all core
            units and draws, with one shape; ``-1`` for a draw without a state
            (:meth:`~solidaritynode_core.service_gap.explanation.CauseDraws.states`).
        staff_travel: Whether the staff travel to the residents for this service.

    Returns:
        One row per cause, cause state that occurs in the draws and gap state, with shares between
        0 and 1: ``probability_set``, the probability of the gap state with the cause set;
        ``probability_as_is``, its probability in the run as it is; ``left_out_share``, the share
        of all draws whose ``z`` was left out; ``not_accurate``, whether that share is above
        :data:`LEFT_OUT_LIMIT`; ``cannot_be_set``, :data:`STAFF_TRAVEL` for access with a car
        where the staff travel (``probability_set`` is then ``None``), otherwise ``None``.

    Spec: Spec 01 §2 (point 10), §4.4, §4.5, R26; OQ-61 (amendments of 2026-12-26).
    """
    gap = np.asarray(states[GAP_STATE], dtype=np.int64)
    used = gap >= 0
    n = int(used.sum())
    if n == 0:
        return []
    gap = gap[used]
    by_cause = {c: np.asarray(states[c], dtype=np.int64)[used] for c in CAUSES}
    as_is = np.bincount(gap, minlength=len(GAP_STATES)) / n
    rows: list[dict[str, Any]] = []
    for cause in CAUSES:
        # One number per combination of the states of the causes held equal.
        z = np.zeros(n, dtype=np.int64)
        for held in HELD_EQUAL[cause]:
            z = z * len(CAUSE_STATES) + by_cause[held]
        n_z = len(CAUSE_STATES) ** len(HELD_EQUAL[cause])
        draws_of_z = np.bincount(z, minlength=n_z)
        reason = STAFF_TRAVEL if staff_travel and cause == "access_car" else None
        for i, cause_state in enumerate(CAUSE_STATES):
            chosen = by_cause[cause] == i
            if not chosen.any():
                continue
            counts = np.bincount(
                z[chosen] * len(GAP_STATES) + gap[chosen], minlength=n_z * len(GAP_STATES)
            ).reshape(n_z, len(GAP_STATES))
            in_state = counts.sum(axis=1)
            seen = in_state > 0
            weights = draws_of_z[seen] / draws_of_z[seen].sum()
            probability = weights @ (counts[seen] / in_state[seen, None])
            left_out = int(draws_of_z[~seen].sum()) / n
            rows.extend(
                {
                    "cause": cause,
                    "cause_state": cause_state,
                    "gap_state": gap_state,
                    "probability_set": None if reason else float(probability[g]),
                    "probability_as_is": float(as_is[g]),
                    "left_out_share": left_out,
                    "not_accurate": left_out > LEFT_OUT_LIMIT,
                    "cannot_be_set": reason,
                }
                for g, gap_state in enumerate(GAP_STATES)
            )
    return rows
