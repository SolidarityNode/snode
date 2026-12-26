"""The Paper 1 BBN: states, CPTs from the draws, queries and explanations (#89; Spec 01 §4.4).

Also the what-if guide of the area (#322; OQ-61).

Known answers on constructed draws: the gap thresholds and terciles of OQ-7, CPTs equal to the
frequencies, an unseen parent combination with a uniform row, the network's answer equal to a
brute-force sum over the joint distribution (an independent NumPy reference, ADR 0004), and the
explanation of one unit from its own draws.
"""

from __future__ import annotations

from itertools import product

import numpy as np
import pytest

from solidaritynode_core.service_gap.bbn import (
    CAUSES,
    GAP_NODE,
    GAP_STATES,
    NODE_STATES,
    PARENTS,
    LearnedNetwork,
    NetworkDraws,
    WhatIf,
    explain_units,
    gap_states,
    learn_network,
    tercile_states,
    what_if_rows,
)


def test_gap_states_follow_the_thresholds() -> None:
    """OQ-7: Low < 10 % ≤ Medium ≤ 30 % < High; zero demand (nan) has no state."""
    states = gap_states([0.0, 0.0999, 0.10, 0.30, 0.3001, np.nan])
    assert states.tolist() == [0, 0, 1, 1, 2, -1]


def test_terciles_of_the_valid_draws() -> None:
    values = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 100.0])
    states, (q1, q2) = tercile_states(values, valid=[1, 1, 1, 1, 1, 1, 0])
    assert (q1, q2) == pytest.approx((2.6667, 4.3333), abs=1e-4)
    assert states.tolist() == [0, 0, 1, 1, 2, 2, -1]
    same, _ = tercile_states(np.zeros(6))
    assert set(same.tolist()) == {0}  # ties share one state


def _random_states(n: int, seed: int) -> dict[str, np.ndarray]:
    """States drawn so that the gap depends on its causes (synthetic)."""
    rng = np.random.default_rng(seed)
    demand = rng.integers(0, 3, n)
    no_car = rng.integers(0, 3, n)
    car = np.clip(no_car + rng.integers(-1, 2, n), 0, 2)
    capacity = np.clip((no_car + car) // 2 + rng.integers(-1, 2, n), 0, 2)
    score = demand - no_car - capacity + rng.normal(0, 1, n)
    gap = np.digitize(score, [-1.5, 0.0])
    gap[rng.random(n) < 0.05] = -1  # zero demand: no state
    return {
        "demand": demand,
        "access_no_car": no_car,
        "access_car": car,
        "capacity_in_reach": capacity,
        GAP_NODE: gap,
    }


def test_cpts_equal_the_frequencies() -> None:
    states = _random_states(5000, 1)
    network = learn_network(states)
    used = states[GAP_NODE] != -1
    assert network.n_draws == int(used.sum())
    rows = network.cpts["access_car"]
    no_car, car = states["access_no_car"][used], states["access_car"][used]
    for row in rows:
        parent = NODE_STATES.index(row["parent_states"]["access_no_car"])
        child = NODE_STATES.index(row["child_state"])
        expected = np.mean(car[no_car == parent] == child)
        assert row["probability"] == pytest.approx(expected)
    # Each row of a CPT sums to 1.
    gap = network.cpts[GAP_NODE]
    totals: dict[tuple[str, ...], float] = {}
    for row in gap:
        key = tuple(row["parent_states"][p] for p in CAUSES)
        totals[key] = totals.get(key, 0.0) + row["probability"]
    assert all(t == pytest.approx(1.0) for t in totals.values())


def test_an_unseen_parent_combination_has_a_uniform_row() -> None:
    states = {
        "demand": np.array([0, 0, 2, 2]),
        "access_no_car": np.array([0, 0, 0, 0]),
        "access_car": np.array([0, 0, 0, 0]),
        "capacity_in_reach": np.array([0, 0, 0, 0]),
        GAP_NODE: np.array([0, 1, 2, 2]),
    }
    network = learn_network(states)
    rows = {
        (r["parent_states"]["demand"], r["child_state"]): r
        for r in network.cpts[GAP_NODE]
        if all(r["parent_states"][p] == "low" for p in CAUSES[1:])
    }
    assert rows[("low", "Low")]["probability"] == 0.5  # 1 of 2
    assert rows[("high", "High")]["probability"] == 1.0  # 2 of 2
    unseen = rows[("medium", "Low")]
    assert (unseen["probability"], unseen["count"]) == (pytest.approx(1 / 3), 0)
    with pytest.raises(ValueError, match="no draw"):
        learn_network({**states, GAP_NODE: np.full(4, -1)})
    with pytest.raises(ValueError, match="state Medium"):
        learn_network({**states, GAP_NODE: np.array([0, 0, 2, 2])}).query("Medium")


def _brute_force(network_cpts: dict, gap_state: str) -> dict[str, dict[str, float]]:
    """``P(cause | gap)`` by summing the joint distribution over every combination (reference)."""

    def p(node: str, assignment: dict[str, str]) -> float:
        for row in network_cpts[node]:
            if row["child_state"] == assignment[node] and all(
                row["parent_states"][q] == assignment[q] for q in PARENTS[node]
            ):
                return float(row["probability"])
        raise AssertionError(node)

    joint: dict[tuple[str, ...], float] = {}
    for combo in product(NODE_STATES, repeat=len(CAUSES)):
        assignment = dict(zip(CAUSES, combo, strict=True)) | {GAP_NODE: gap_state}
        joint[combo] = float(np.prod([p(n, assignment) for n in PARENTS]))
    total = sum(joint.values())
    return {
        cause: {s: sum(v for c, v in joint.items() if c[i] == s) / total for s in NODE_STATES}
        for i, cause in enumerate(CAUSES)
    }


def test_the_query_equals_the_brute_force_reference() -> None:
    network = learn_network(_random_states(5000, 2))
    for gap_state in GAP_STATES:
        answer = network.query(gap_state)
        reference = _brute_force(dict(network.cpts), gap_state)
        for cause in CAUSES:
            for state in NODE_STATES:
                assert answer[cause][state] == pytest.approx(reference[cause][state], abs=1e-9)


def test_a_unit_is_explained_by_its_own_draws() -> None:
    """Unit U2 has 4 draws: 3 High, all 3 with low access without a car; 1 Low."""
    states = {
        "demand": np.array([[1, 1, 1, 1], [1, 1, 1, 1]]),
        "access_no_car": np.array([[2, 2, 2, 2], [0, 0, 0, 2]]),
        "access_car": np.array([[2, 2, 2, 2], [1, 1, 1, 2]]),
        "capacity_in_reach": np.array([[2, 2, 2, 2], [1, 1, 1, 2]]),
        GAP_NODE: np.array([[0, 0, 0, -1], [2, 2, 2, 0]]),
    }
    zeros = np.zeros((2, 4))
    draws = NetworkDraws(("U1", "U2"), dict.fromkeys(CAUSES, zeros), zeros)
    rows = explain_units(draws, learn_network(states), states)
    u1 = {r["gap_state"] for r in rows if r["unit_id"] == "U1"}
    assert u1 == {"Low"}  # its draw without a state is left out
    high = [r for r in rows if r["unit_id"] == "U2" and r["gap_state"] == "High"]
    low_no_car = next(
        r for r in high if r["cause"] == "access_no_car" and r["cause_state"] == "low"
    )
    assert (low_no_car["unit"], low_no_car["unit_all"]) == (1.0, 0.75)
    assert low_no_car["gap_state_share"] == 0.75
    assert low_no_car["network"] == pytest.approx(1.0)  # every High draw has it
    assert low_no_car["most_likely"] is True
    assert sum(r["most_likely"] for r in high) == 1
    with pytest.raises(ValueError, match="shape"):
        NetworkDraws(("U1",), dict.fromkeys(CAUSES, zeros), zeros)


def _hand_network() -> LearnedNetwork:
    """20 draws, demand always low, both accesses equal (synthetic, OQ-61).

    | access | capacity | draws | High |
    | ------ | -------- | ----- | ---- |
    | low    | low      | 8     | 6    |
    | low    | high     | 2     | 1    |
    | high   | low      | 2     | 1    |
    | high   | high     | 8     | 0    |
    """
    cells = [(0, 0, 8, 6), (0, 2, 2, 1), (2, 0, 2, 1), (2, 2, 8, 0)]
    access = np.concatenate([np.full(n, a) for a, _, n, _ in cells])
    return learn_network(
        {
            "demand": np.zeros(20),
            "access_no_car": access,
            "access_car": access,
            "capacity_in_reach": np.concatenate([np.full(n, c) for _, c, n, _ in cells]),
            GAP_NODE: np.concatenate([[2] * high + [0] * (n - high) for *_, n, high in cells]),
        }
    )


def test_what_if_equals_the_back_door_sum_by_hand() -> None:
    """Setting capacity in reach keeps access as it is: half low, half high (10 draws each)."""
    network = _hand_network()
    high = network.what_if("capacity_in_reach", "high")
    # 0.5 x 1/2 + 0.5 x 0/8; where it *is* high the gap is High in 1 of 10 draws.
    assert high.probability == pytest.approx({"Low": 0.75, "Medium": 0.0, "High": 0.25})
    assert high.without == pytest.approx({"Low": 0.6, "Medium": 0.0, "High": 0.4})  # 8 of 20
    assert (high.never_drawn_share, high.accurate) == (0.0, True)
    # 0.5 x 6/8 + 0.5 x 1/2
    assert network.what_if("capacity_in_reach", "low").probability["High"] == pytest.approx(0.625)
    # Access without a car moves access with a car and capacity in reach: 0.2 x 1/2 + 0.8 x 0.
    assert network.what_if("access_no_car", "high").probability["High"] == pytest.approx(0.1)
    assert network.what_if("demand", "low").probability["High"] == pytest.approx(0.4)


def test_the_share_on_combinations_never_drawn_marks_the_answer() -> None:
    """No draw has low access without a car and high access with one: half of the weight."""
    answer = _hand_network().what_if("access_car", "high")
    assert answer.never_drawn_share == pytest.approx(0.5)
    assert answer.probability["High"] == pytest.approx(0.5 / 3 + 0.5 * 0.1)  # uniform row: 1/3
    assert not answer.accurate
    assert WhatIf("demand", "low", {}, {}, 0.05).accurate  # marked only above 5 %
    assert not WhatIf("demand", "low", {}, {}, 0.0501).accurate


def test_what_if_rows_leave_out_states_never_seen_and_name_what_cannot_be_set() -> None:
    network = _hand_network()
    rows = what_if_rows(network, staff_travel=True)
    assert {(r["cause"], r["cause_state"]) for r in rows} == {
        ("demand", "low"),
        *((c, s) for c in CAUSES[1:] for s in ("low", "high")),
    }
    assert len(rows) == 7 * len(GAP_STATES)
    # Where the staff travel, access with a car alone cannot be set; the answer is still there.
    assert {r["cause"] for r in rows if r["cannot_set"] == "staff_travel"} == {"access_car"}
    assert all(r["cannot_set"] for r in rows if r["cause"] == "access_car")
    assert all(r["cannot_set"] is None for r in what_if_rows(network, staff_travel=False))
    with pytest.raises(ValueError, match="no draw has demand in the state high"):
        network.what_if("demand", "high")
    with pytest.raises(ValueError, match="unknown cause"):
        network.what_if(GAP_NODE, "High")


def _brute_force_do(
    network: LearnedNetwork, cause: str, state: str
) -> tuple[dict[str, float], float]:
    """``P(gap | do(cause))`` and the never-drawn share, by the truncated product (reference)."""
    index = {
        (node, *(r["parent_states"][p] for p in PARENTS[node]), r["child_state"]): r
        for node, rows in network.cpts.items()
        for r in rows
    }
    answer, unseen = dict.fromkeys(GAP_STATES, 0.0), 0.0
    for d, n, c, k in product(NODE_STATES, repeat=4):
        factors = {
            "demand": ("demand", d),
            "access_no_car": ("access_no_car", n),
            "access_car": ("access_car", n, c),
            "capacity_in_reach": ("capacity_in_reach", n, c, k),
        }
        if factors.pop(cause)[-1] != state:
            continue
        weight = float(np.prod([index[key]["probability"] for key in factors.values()]))
        gap = {g: index[(GAP_NODE, d, n, c, k, g)] for g in GAP_STATES}
        for g in GAP_STATES:
            answer[g] += weight * gap[g]["probability"]
        if sum(r["count"] for r in gap.values()) == 0:
            unseen += weight
    return answer, unseen


@pytest.mark.parametrize("n", [60, 5000])  # 60 draws leave many combinations never drawn
def test_what_if_equals_the_brute_force_reference(n: int) -> None:
    network = learn_network(_random_states(n, 4))
    shares = []
    for cause, state in product(CAUSES, NODE_STATES):
        answer = network.what_if(cause, state)
        reference, unseen = _brute_force_do(network, cause, state)
        assert answer.probability == pytest.approx(reference, abs=1e-9)
        assert answer.never_drawn_share == pytest.approx(unseen, abs=1e-9)
        shares.append(unseen)
    assert max(shares) > 0


def test_no_network_connection_is_opened(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR 0004: pgmpy brings an HTTP client; learning and queries must never use it."""
    import socket

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("core.bayes opened a network connection")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    network = learn_network(_random_states(500, 3))
    assert network.query("High")["demand"]["high"] > 0
    assert network.what_if("demand", "high").probability["High"] > 0
