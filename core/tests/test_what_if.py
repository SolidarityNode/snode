"""The what-if guide of the area, computed from the draws (#322; Spec 01 §4.4, R26; OQ-61).

Known answers by hand on constructed draws where the causes move together, and on the demo (all
residents, social services desk, 10,000 draws, seed 1) the numbers of the issue.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from solidaritynode_core.model import ModelResult
from solidaritynode_core.service_gap.explanation import CAUSES, GAP_STATE, GAP_STATES
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from solidaritynode_core.service_gap.what_if import STAFF_TRAVEL, what_if
from tests.fixtures import packages

DESK, HOME_CARE = "S-SD", "S-HC"

#: Two units: five draws with low access, three with medium and two with high, and two draws
#: without a state. The capacity in reach follows the access and is never low where access is high.
ACCESS = [[0, 0, 0, 0, 0, -1], [1, 1, 1, 2, 2, -1]]
SMALL = {
    "demand": np.array([[0, 0, 0, 0, 0, -1], [0, 0, 0, 0, 0, -1]]),
    "access_no_car": np.array(ACCESS),
    "access_car": np.array(ACCESS),
    "capacity_in_reach": np.array([[0, 0, 0, 0, 2, -1], [0, 2, 2, 2, 1, -1]]),
    GAP_STATE: np.array([[2, 2, 2, 0, 1, -1], [2, 0, 2, 0, 0, -1]]),
}


def _answer(rows: list[dict[str, Any]], cause: str, state: str) -> list[dict[str, Any]]:
    """The rows of one answer: one per gap state, in order."""
    found = [r for r in rows if (r["cause"], r["cause_state"]) == (cause, state)]
    assert [r["gap_state"] for r in found] == list(GAP_STATES)
    return found


def test_setting_a_cause_by_hand() -> None:
    """Capacity in reach high: High in 0 of 1, 1 of 2 and 0 of 1 draws at low, medium, high access.

    5/10 × 0 + 3/10 × 1/2 + 2/10 × 0 = 0.15, where 1 of the 4 draws with high capacity is High.
    """
    answer = _answer(what_if(SMALL, staff_travel=False), "capacity_in_reach", "high")
    assert [r["probability_set"] for r in answer] == pytest.approx([0.35, 0.5, 0.15])
    assert [r["probability_as_is"] for r in answer] == [0.4, 0.1, 0.5]
    assert {(r["left_out_share"], r["not_accurate"]) for r in answer} == {(0.0, False)}
    assert {r["cannot_be_set"] for r in answer} == {None}


def test_a_combination_never_drawn_is_left_out_by_hand() -> None:
    """Capacity in reach low never occurs with high access (2 draws of 10).

    The shares 5/10 and 3/10 become 5/8 and 3/8: 5/8 × 3/4 + 3/8 × 1 = 27/32.
    """
    rows = what_if(SMALL, staff_travel=False)
    answer = _answer(rows, "capacity_in_reach", "low")
    assert [r["probability_set"] for r in answer] == pytest.approx([5 / 32, 0, 27 / 32])
    assert {(r["left_out_share"], r["not_accurate"]) for r in answer} == {(0.2, True)}


def test_access_without_a_car_holds_nothing_equal() -> None:
    """Setting it is the same as observing it: High in 3 of the 5 draws with low access."""
    answer = _answer(what_if(SMALL, staff_travel=False), "access_no_car", "low")
    assert [r["probability_set"] for r in answer] == pytest.approx([1 / 5, 1 / 5, 3 / 5])
    assert {r["left_out_share"] for r in answer} == {0.0}


def test_access_with_a_car_holds_access_without_a_car_equal_and_not_the_rest() -> None:
    """Without a car low in draws 1 to 4, high in 5 and 6; with a car high in 4 and 5 only.

    High gap with a car high: 4/6 × 1 (draw 4) + 2/6 × 0 (draw 5) = 2/3.
    """
    states = {
        "demand": [[0, 1, 2, 0, 1, 2]],
        "access_no_car": [[0, 0, 0, 0, 2, 2]],
        "access_car": [[0, 0, 0, 2, 2, 0]],
        "capacity_in_reach": [[0, 1, 2, 0, 1, 2]],
        GAP_STATE: [[2, 0, 0, 2, 0, 0]],
    }
    high = _answer(what_if(states, staff_travel=False), "access_car", "high")[2]
    assert high["probability_set"] == pytest.approx(2 / 3)
    assert high["left_out_share"] == 0.0


def test_demand_is_compared_with_the_same_access() -> None:
    """High demand only where access is low: of the draws with low access, 2 of 3 are High.

    With high access (1 draw of 4) demand is never high, so a quarter of the draws is left out.
    """
    states = {
        "demand": [[2, 2, 2, 0]],
        "access_no_car": [[0, 0, 0, 2]],
        "access_car": [[0, 0, 0, 2]],
        "capacity_in_reach": [[0, 0, 0, 0]],
        GAP_STATE: [[2, 2, 0, 0]],
    }
    high = _answer(what_if(states, staff_travel=False), "demand", "high")[2]
    assert high["probability_set"] == pytest.approx(2 / 3)
    assert high["left_out_share"] == 0.25


def test_a_cause_state_never_seen_gives_no_answer() -> None:
    rows = what_if(SMALL, staff_travel=False)
    assert {r["cause_state"] for r in rows if r["cause"] == "demand"} == {"low"}
    assert {r["cause"] for r in rows} == set(CAUSES)
    assert len(rows) == (1 + 3 + 3 + 3) * 3


@pytest.mark.parametrize(("never", "marked"), [(1, False), (2, True)])
def test_the_mark_is_above_five_percent(never: int, marked: bool) -> None:
    """Of 20 draws, capacity in reach is low in every one except where access is high."""
    access = np.array([2] * never + [0] * (20 - never))
    states = {
        "demand": np.zeros(20),
        "access_no_car": access,
        "access_car": access,
        "capacity_in_reach": access,
        GAP_STATE: np.zeros(20),
    }
    row = _answer(what_if(states, staff_travel=False), "capacity_in_reach", "low")[0]
    assert (row["left_out_share"], row["not_accurate"]) == (never / 20, marked)


def test_where_the_staff_travel_access_with_a_car_cannot_be_set() -> None:
    residents = what_if(SMALL, staff_travel=False)
    staff = what_if(SMALL, staff_travel=True)
    for before, after in zip(residents, staff, strict=True):
        if after["cause"] == "access_car":
            assert after == before | {"probability_set": None, "cannot_be_set": STAFF_TRAVEL}
        else:
            assert after == before


def test_draws_without_a_state_give_no_answer() -> None:
    assert what_if({c: [[-1, -1]] for c in (*CAUSES, GAP_STATE)}, staff_travel=False) == []


# --- The demo ----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def demo() -> ModelResult:
    """The current situation of demo package 1.0.0, 10,000 draws, seed 1."""
    config = {"n_samples": 10_000}
    return run_paper1_service_gap(packages.load("1.0.0"), None, config, 1, lambda _: None)


def _lens(result: ModelResult, table: str, service: str) -> list[dict[str, Any]]:
    """The rows of a table for all residents and one service."""
    rows = result.tables[table]
    return [dict(r) for r in rows if (r["group_id"], r["service_id"]) == ("ALL", service)]


def test_the_guide_on_the_demo(demo: ModelResult) -> None:
    rows = _lens(demo, "gap_what_if", DESK)
    percent = {
        (r["cause"], r["cause_state"]): round(100 * r["probability_set"], 1)
        for r in rows
        if r["gap_state"] == "High"
    }
    assert percent["capacity_in_reach", "high"] == 15.9
    assert percent["capacity_in_reach", "low"] == 49.8
    assert percent["demand", "low"] == 18.6
    assert {round(100 * r["probability_as_is"], 1) for r in rows if r["gap_state"] == "High"} == {
        34.4
    }


def test_setting_differs_from_observing_on_the_demo(demo: ModelResult) -> None:
    """Where capacity in reach is high the gap is High in 11.1 %; set high, in 15.9 %."""
    draws = {
        r["gap_state"]: r["area"] * r["area_draws"]
        for r in _lens(demo, "gap_explanations", DESK)
        if (r["cause"], r["cause_state"]) == ("capacity_in_reach", "high")
    }
    assert round(100 * draws["High"] / sum(draws.values()), 1) == 11.1


def test_every_answer_of_the_demo_is_a_distribution(demo: ModelResult) -> None:
    answers: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for r in demo.tables["gap_what_if"]:
        key = ("group_id", "service_id", "cause", "cause_state")
        answers.setdefault(tuple(r[k] for k in key), []).append(dict(r))
    assert len(answers) == 96  # 4 lenses x 2 services x 4 causes x 3 states
    for key, rows in answers.items():
        not_set = key[1] == HOME_CARE and key[2] == "access_car"
        assert {r["cannot_be_set"] for r in rows} == {STAFF_TRAVEL if not_set else None}
        assert sum(r["probability_as_is"] for r in rows) == pytest.approx(1)
        if not_set:
            assert {r["probability_set"] for r in rows} == {None}
        else:
            assert sum(r["probability_set"] for r in rows) == pytest.approx(1)
    assert sum(rows[0]["not_accurate"] for rows in answers.values()) == 13
    assert demo.diagnostics["explanation"]["what_if_left_out_limit"] == 0.05
