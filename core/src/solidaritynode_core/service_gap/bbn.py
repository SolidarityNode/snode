"""The Paper 1 BBN: node states, CPTs learned from the draws, and explanations (Spec 01 §4.4).

One network per group (and the all-residents lens) and service, with the structure decided
provisionally in OQ-50: Demand, Access without a car, Access with a car and Capacity in reach
are the causes of the Service gap state; Access without a car → Access with a car, and both
access nodes → Capacity in reach. The network **explains** the computed gap; it never produces a
second gap figure (OQ-4).

Discretisation (OQ-7, ADR 0005): the gap state by the provisional gap-ratio thresholds
(Low < 10 % ≤ Medium ≤ 30 % < High); every other node in terciles of its draws over all core units
of the network; each draw is hard evidence; a draw with zero demand has no state.

CPTs are the frequencies of the states in the draws (maximum likelihood on complete data). A
parent combination that never occurs has a uniform row, flagged with count 0. Queries use exact
inference (variable elimination) in pgmpy (ADR 0004).

Explanations (maintainer, 2026-12-15, #89): **per spatial unit**, from the unit's own draws
(among its draws in a gap state, how often each cause is in each state, next to how often in all
its draws); **per area**, from the network (``P(cause state | gap state)`` over all core units).

What-if guide (OQ-61, amended 2026-12-26; #322): for the area only, ``P(gap state | do(cause =
state))``, the probability of each gap state if only that cause were set. A guide to which
scenario to try, never a result: probabilities only, no service units. An answer may need
combinations of causes that no draw holds; the share of its weight on them goes with it, and
above :data:`NEVER_DRAWN_LIMIT` the answer is marked as not accurate.
"""

from __future__ import annotations

import warnings
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from itertools import product
from typing import Any

import numpy as np
import numpy.typing as npt

from solidaritynode_core.accessibility import GAP_RATIO_THRESHOLDS

__all__ = [
    "ADVERSE",
    "CAUSES",
    "GAP_NODE",
    "GAP_STATES",
    "NEVER_DRAWN_LIMIT",
    "NODE_STATES",
    "PARENTS",
    "LearnedNetwork",
    "NetworkDraws",
    "WhatIf",
    "explain_units",
    "gap_states",
    "learn_network",
    "tercile_states",
    "what_if_rows",
]

GAP_NODE = "service_gap_state"
"""Name of the target node (BN-TARGET, Spec 01 §4.4)."""
GAP_STATES = ("Low", "Medium", "High")
"""States of the service gap (OQ-7)."""
NODE_STATES = ("low", "medium", "high")
"""States of every other node: terciles of its draws (OQ-7, ADR 0005)."""
CAUSES = ("demand", "access_no_car", "access_car", "capacity_in_reach")
"""The causes of the gap state, in reading order (OQ-50)."""
PARENTS: Mapping[str, tuple[str, ...]] = {
    "demand": (),
    "access_no_car": (),
    "access_car": ("access_no_car",),
    "capacity_in_reach": ("access_no_car", "access_car"),
    GAP_NODE: CAUSES,
}
"""Parents of each node (OQ-50, decided provisionally 2026-12-10)."""
ADVERSE: Mapping[str, str] = {
    "demand": "high",
    "access_no_car": "low",
    "access_car": "low",
    "capacity_in_reach": "low",
}
"""The state of each cause that goes with a larger gap (more demand, less access or capacity)."""
NEVER_DRAWN_LIMIT = 0.05
"""A what-if answer with a larger share of its weight on combinations of causes never drawn is
marked as not accurate (OQ-61 amended 2026-12-26; provisional)."""
_NO_STATE = -1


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
        values: Draws of one node over all core units of the network.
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
class NetworkDraws:
    """Node values of one network (group and service) per core unit and draw (Spec 01 R26).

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
        """Check that every node has one row per unit and the same draws as the gap ratio."""
        shape = (len(self.units), self.gap_ratio.shape[-1])
        if self.gap_ratio.shape != shape:
            raise ValueError(f"gap ratio: shape {self.gap_ratio.shape}, expected {shape}")
        for name in CAUSES:
            if self.values[name].shape != shape:
                raise ValueError(f"{name}: shape {self.values[name].shape}, expected {shape}")

    def states(self) -> tuple[dict[str, npt.NDArray[np.int64]], dict[str, tuple[float, float]]]:
        """States of every node per unit and draw, and the tercile cut points per cause."""
        gap = gap_states(self.gap_ratio)
        valid = gap != _NO_STATE
        states: dict[str, npt.NDArray[np.int64]] = {GAP_NODE: gap}
        cuts: dict[str, tuple[float, float]] = {}
        for cause in CAUSES:
            states[cause], cuts[cause] = tercile_states(self.values[cause], valid)
        return states, cuts


@dataclass(frozen=True)
class WhatIf:
    """One what-if answer of the network for the area: a guide, not a result (OQ-61).

    Attributes:
        cause: The cause that is set, one of :data:`CAUSES`.
        cause_state: The state it is set to, one of :data:`NODE_STATES`.
        probability: ``P(gap state | do(cause = cause_state))`` per gap state.
        without: ``P(gap state)`` per gap state, from the same network with nothing set.
        never_drawn_share: Share (0 to 1) of the answer's weight on combinations of causes that
            no draw holds, whose row in the probability table is uniform.
    """

    cause: str
    cause_state: str
    probability: Mapping[str, float]
    without: Mapping[str, float]
    never_drawn_share: float

    @property
    def accurate(self) -> bool:
        """False above :data:`NEVER_DRAWN_LIMIT` (OQ-61 amended 2026-12-26)."""
        return self.never_drawn_share <= NEVER_DRAWN_LIMIT


@dataclass(frozen=True)
class LearnedNetwork:
    """A network with CPTs learned from the draws (Spec 01 §4.4, R26; ADR 0004).

    Attributes:
        cpts: Per node, rows ``{parent_states, child_state, probability, count}``.
        n_draws: Number of (unit, draw) pairs with a gap state, used for learning.
    """

    cpts: Mapping[str, tuple[Mapping[str, Any], ...]]
    n_draws: int

    @cached_property
    def _model(self) -> Any:  # noqa: ANN401 (pgmpy has no types)
        with warnings.catch_warnings():
            # pgmpy 1.1.2 announces a renamed estimator on import; core does not use it.
            warnings.simplefilter("ignore", FutureWarning)
            from pgmpy.factors.discrete import TabularCPD
            from pgmpy.models import DiscreteBayesianNetwork

        edges = [(p, child) for child, parents in PARENTS.items() for p in parents]
        model = DiscreteBayesianNetwork(edges)
        for node, parents in PARENTS.items():
            child_states = GAP_STATES if node == GAP_NODE else NODE_STATES
            rows = self.cpts[node]
            combos = list(product(NODE_STATES, repeat=len(parents)))
            table = np.zeros((len(child_states), len(combos)))
            index = {
                (tuple(r["parent_states"][p] for p in parents), r["child_state"]): r["probability"]
                for r in rows
            }
            for j, combo in enumerate(combos):
                for i, state in enumerate(child_states):
                    table[i, j] = index[(combo, state)]
            model.add_cpds(
                TabularCPD(
                    node,
                    len(child_states),
                    table,
                    evidence=list(parents) or None,
                    evidence_card=[len(NODE_STATES)] * len(parents) or None,
                    state_names={
                        node: list(child_states),
                        **{p: list(NODE_STATES) for p in parents},
                    },
                )
            )
        model.check_model()
        return model

    def query(self, gap_state: str) -> dict[str, dict[str, float]]:
        """``P(cause = state | service gap = gap_state)`` for every cause, by exact inference.

        Args:
            gap_state: One of :data:`GAP_STATES` that occurs in the draws, as hard evidence.

        Returns:
            Per cause, the probability of each of its states.

        Spec: Spec 01 §2 (point 10), §4.4; OQ-50; ADR 0004.
        """
        if not any(r["count"] for r in self.cpts[GAP_NODE] if r["child_state"] == gap_state):
            raise ValueError(f"no draw has the service gap state {gap_state}")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            from pgmpy.inference import VariableElimination

        engine = VariableElimination(self._model)
        out: dict[str, dict[str, float]] = {}
        for cause in CAUSES:
            factor = engine.query([cause], evidence={GAP_NODE: gap_state}, show_progress=False)
            names = factor.state_names[cause]
            out[cause] = {str(s): float(v) for s, v in zip(names, factor.values, strict=True)}
        return out

    def seen(self, cause: str, state: str) -> bool:
        """Whether any draw used for learning has ``cause`` in ``state``."""
        return any(r["count"] for r in self.cpts[cause] if r["child_state"] == state)

    @cached_property
    def _without(self) -> dict[str, float]:
        """``P(gap state)`` with nothing set, by exact inference."""
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            from pgmpy.inference import VariableElimination

        factor = VariableElimination(self._model).query([GAP_NODE], show_progress=False)
        return _by_state(factor)

    def what_if(self, cause: str, state: str) -> WhatIf:
        """``P(gap state | do(cause = state))``, next to ``P(gap state)``: a guide, not a result.

        The cause is set and the others keep their own probabilities: its causes do not follow
        it (no reading back from effect to cause), its effects do (setting access without a car
        also moves access with a car and capacity in reach). Computed by adjusting for the
        cause's parents (back-door sum) with exact inference.

        Args:
            cause: One of :data:`CAUSES`.
            state: One of :data:`NODE_STATES` that occurs in the draws.

        Returns:
            Probabilities (0 to 1) of the gap states with and without the intervention, and the
            share of the answer's weight on combinations of causes never drawn.

        Raises:
            ValueError: For an unknown cause, or a state no draw has.

        Spec: Spec 01 §2 (point 10), §4.5; OQ-61 (amended 2026-12-26), OQ-50; ADR 0004.
        """
        if cause not in CAUSES:
            raise ValueError(f"unknown cause {cause}")
        if not self.seen(cause, state):
            raise ValueError(f"no draw has {cause} in the state {state}")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            from pgmpy.inference import CausalInference

        factor = CausalInference(self._model).query(
            [GAP_NODE], do={cause: state}, show_progress=False
        )
        return WhatIf(
            cause, state, _by_state(factor), self._without, self._never_drawn_share(cause, state)
        )

    def _never_drawn_share(self, cause: str, state: str) -> float:
        """Share of the weight of ``do(cause = state)`` on combinations of causes never drawn.

        The weight of a combination is the product of the other causes' probabilities given
        their parents, with ``cause`` fixed (OQ-61 amended 2026-12-26, point 1).
        """
        table = {
            node: {
                (*(r["parent_states"][p] for p in PARENTS[node]), r["child_state"]): r
                for r in self.cpts[node]
            }
            for node in PARENTS
        }
        share = 0.0
        for combo in product(NODE_STATES, repeat=len(CAUSES)):
            at = dict(zip(CAUSES, combo, strict=True))
            if at[cause] != state or any(table[GAP_NODE][(*combo, g)]["count"] for g in GAP_STATES):
                continue
            weight = 1.0
            for node in CAUSES:
                if node != cause:
                    row = table[node][(*(at[p] for p in PARENTS[node]), at[node])]
                    weight *= row["probability"]
            share += weight
        return share


def _by_state(factor: Any) -> dict[str, float]:  # noqa: ANN401 (pgmpy has no types)
    """Probability per gap state of a pgmpy factor over the gap node."""
    names = factor.state_names[GAP_NODE]
    return {str(s): float(v) for s, v in zip(names, factor.values, strict=True)}


def learn_network(states: Mapping[str, npt.ArrayLike]) -> LearnedNetwork:
    """Learn every CPT of the network as the frequencies of its states in the draws.

    Args:
        states: Per node, state indices (``-1`` for no state) of the same shape; only the
            entries where the gap has a state are used (ADR 0005 point 5).

    Returns:
        The CPTs. A parent combination that never occurs gets a uniform row with count 0.

    Raises:
        ValueError: If no draw has a gap state.

    Spec: Spec 01 §4.4, R26; OQ-4 (CPTs learned from the draws), OQ-50; ADR 0004, ADR 0005.
    """
    flat = {k: np.asarray(v, dtype=np.int64).ravel() for k, v in states.items()}
    used = flat[GAP_NODE] != _NO_STATE
    n = int(used.sum())
    if n == 0:
        raise ValueError("no draw has a service gap state: the network cannot be learned")
    cpts: dict[str, tuple[Mapping[str, Any], ...]] = {}
    for node, parents in PARENTS.items():
        child_states = GAP_STATES if node == GAP_NODE else NODE_STATES
        child = flat[node][used]
        parent_values = [flat[p][used] for p in parents]
        rows: list[Mapping[str, Any]] = []
        for combo in product(range(len(NODE_STATES)), repeat=len(parents)):
            mask = np.ones(n, dtype=bool)
            for values, index in zip(parent_values, combo, strict=True):
                mask &= values == index
            total = int(mask.sum())
            counts = np.bincount(child[mask], minlength=len(child_states))
            for i, state in enumerate(child_states):
                rows.append(
                    {
                        "parent_states": {
                            p: NODE_STATES[s] for p, s in zip(parents, combo, strict=True)
                        },
                        "child_state": state,
                        "probability": float(counts[i] / total)
                        if total
                        else 1.0 / len(child_states),
                        "count": int(counts[i]),
                    }
                )
        cpts[node] = tuple(rows)
    return LearnedNetwork(cpts, n)


def explain_units(
    draws: NetworkDraws, network: LearnedNetwork, states: Mapping[str, npt.ArrayLike]
) -> list[dict[str, Any]]:
    """Explanation rows per unit, gap state, cause and cause state (maintainer, 2026-12-15).

    For each core unit and each gap state that occurs in its draws: the share of its draws in
    that state; for each cause state, the share of those draws in it (``unit``), the share of all
    the unit's draws with a gap state in it (``unit_all``), and the network's
    ``P(cause state | gap state)`` over all core units (``network``). ``adverse`` marks the cause
    state that goes with a larger gap (:data:`ADVERSE`); ``most_likely`` marks, per unit and gap
    state, the cause whose adverse state is most frequent among the unit's draws.

    Spec: Spec 01 §2 (point 10), §4.5 (BBN explanation, per cell and per area); OQ-4, OQ-50.
    """
    gap = np.asarray(states[GAP_NODE], dtype=np.int64)
    rows: list[dict[str, Any]] = []
    answers: dict[str, dict[str, dict[str, float]]] = {}
    for u, unit in enumerate(draws.units):
        has_state = gap[u] != _NO_STATE
        n_unit = int(has_state.sum())
        if n_unit == 0:
            continue
        for g, gap_state in enumerate(GAP_STATES):
            in_state = gap[u] == g
            n_state = int(in_state.sum())
            if n_state == 0:
                continue
            if gap_state not in answers:
                answers[gap_state] = network.query(gap_state)
            unit_rows = []
            for cause in CAUSES:
                cause_states = np.asarray(states[cause], dtype=np.int64)[u]
                for c, cause_state in enumerate(NODE_STATES):
                    unit_rows.append(
                        {
                            "unit_id": unit,
                            "gap_state": gap_state,
                            "gap_state_share": n_state / n_unit,
                            "draws": n_state,
                            "cause": cause,
                            "cause_state": cause_state,
                            "adverse": ADVERSE[cause] == cause_state,
                            "unit": float(np.mean(cause_states[in_state] == c)),
                            "unit_all": float(np.mean(cause_states[has_state] == c)),
                            "network": answers[gap_state][cause][cause_state],
                        }
                    )
            adverse = [r for r in unit_rows if r["adverse"]]
            top = max(adverse, key=lambda r: (r["unit"], r["network"]))
            for r in unit_rows:
                r["most_likely"] = r["adverse"] and r["cause"] == top["cause"]
            rows.extend(unit_rows)
    return rows


def what_if_rows(network: LearnedNetwork, *, staff_travel: bool) -> list[dict[str, Any]]:
    """What-if rows of one network, per cause, cause state and gap state (OQ-61; #322).

    Every cause state seen in the draws has an answer; a state never seen has no row. Each row
    has ``probability`` (the cause set) and ``without`` (nothing set), both probabilities of
    ``gap_state``; ``never_drawn_share``; ``accurate`` (false above :data:`NEVER_DRAWN_LIMIT`);
    and ``cannot_set``, the reason why this cause cannot be set alone, or ``None``. Where the
    staff travel, access with a car carries the reason ``staff_travel``: both accesses are the
    staff's (R12), so no draw separates them, and a reader is told so instead of a probability.

    Args:
        network: The network of one group and service, learned over all core units.
        staff_travel: Whether the staff of the service travel to the residents (OQ-5).

    Spec: Spec 01 §2 (point 10), §4.5; OQ-61 (amended 2026-12-26).
    """
    rows: list[dict[str, Any]] = []
    for cause in CAUSES:
        for state in NODE_STATES:
            if not network.seen(cause, state):
                continue
            answer = network.what_if(cause, state)
            rows.extend(
                {
                    "cause": cause,
                    "cause_state": state,
                    "gap_state": gap_state,
                    "probability": answer.probability[gap_state],
                    "without": answer.without[gap_state],
                    "never_drawn_share": answer.never_drawn_share,
                    "accurate": answer.accurate,
                    "cannot_set": "staff_travel"
                    if staff_travel and cause == "access_car"
                    else None,
                }
                for gap_state in GAP_STATES
            )
    return rows
