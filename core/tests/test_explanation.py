"""Explanations and statements counted in the draws (#391; Spec 01 §4.4, R26; OQ-4, OQ-50, OQ-7).

Known answers by hand on constructed draws, and on the demo (all residents, 10,000 draws, seed 1)
the numbers of the issue.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from solidaritynode_core.model import ModelResult
from solidaritynode_core.service_gap.explanation import (
    CAUSES,
    GAP_STATE,
    STATEMENT_LIMITS,
    CauseDraws,
    explain,
    gap_states,
    named_dependence,
    separation,
    state_causes,
    tercile_states,
)
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from tests.fixtures import packages

DESK, HOME_CARE = "S-SD", "S-HC"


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


# --- Shares ------------------------------------------------------------------------------------

#: Two units and one without demand, four draws each. U1: 2 Low, 1 High, 1 without a state.
#: U2: 1 Low, 3 High. Low access without a car: in U1's High draw no, in U2's High draws 2 of 3.
SMALL = {
    "demand": np.array([[0, 1, 2, 2], [1, 1, 2, 0], [0, 0, 0, 0]]),
    "access_no_car": np.array([[2, 2, 2, 0], [0, 0, 1, 0], [0, 0, 0, 0]]),
    "access_car": np.array([[2, 2, 2, 0], [1, 1, 1, 2], [0, 0, 0, 0]]),
    "capacity_in_reach": np.array([[2, 2, 0, 0], [0, 1, 1, 2], [0, 0, 0, 0]]),
    GAP_STATE: np.array([[0, 0, 2, -1], [2, 2, 2, 0], [-1, -1, -1, -1]]),
}


def _row(rows: list[dict[str, Any]], unit: str, gap: str, cause: str, state: str) -> dict[str, Any]:
    (row,) = (
        r
        for r in rows
        if (r["unit_id"], r["gap_state"], r["cause"], r["cause_state"]) == (unit, gap, cause, state)
    )
    return row


def test_the_shares_of_the_unit_and_the_area_equal_the_counts() -> None:
    rows = explain(("U1", "U2", "U3"), SMALL)
    row = _row(rows, "U2", "High", "access_no_car", "low")
    assert row["adverse"] is True
    assert (row["draws"], row["gap_state_share"]) == (3, 3 / 4)
    assert (row["unit"], row["unit_all"]) == (2 / 3, 3 / 4)  # 2 of 3 High draws; 3 of 4 draws
    # The area: 4 High draws of 7 with a state, 2 with low access; 3 of the 7 have it at all.
    assert (row["area_draws"], row["area_gap_state_share"]) == (4, 4 / 7)
    assert (row["area"], row["area_all"]) == (2 / 4, 3 / 7)
    low = _row(rows, "U1", "Low", "demand", "low")
    assert (low["unit"], low["unit_all"]) == (1 / 2, 1 / 3)  # the draw without a state is left out
    assert (low["area"], low["area_all"]) == (2 / 3, 2 / 7)


def test_a_gap_state_without_draws_and_a_unit_without_demand_give_no_row() -> None:
    rows = explain(("U1", "U2", "U3"), SMALL)
    assert {r["gap_state"] for r in rows} == {"Low", "High"}  # Medium occurs in no draw
    assert {r["unit_id"] for r in rows} == {"U1", "U2"}  # U3 has no demand (OQ-7)
    assert len(rows) == 2 * 2 * 4 * 3
    assert explain(("U3",), {k: v[2:] for k, v in SMALL.items()}) == []


# --- What a high gap depends on ----------------------------------------------------------------


def test_the_separation_by_hand_with_a_tie() -> None:
    """High draws 2 and 3, others 1, 2 and 2: 3 pairs larger, 0 smaller for 3; 1 and 2 ties for 2.

    (3 + 1 + 2 × ½) / 6 = 5/6, so 33.33 points above 50 %.
    """
    assert separation([2, 3, 1, 2, 2], [1, 1, 0, 0, 0]) == pytest.approx(100 / 3, abs=1e-6)
    # Without its sign: the same draws with the values turned round give the same.
    assert separation([-2, -3, -1, -2, -2], [1, 1, 0, 0, 0]) == pytest.approx(100 / 3, abs=1e-6)
    assert separation([5, 6, 1, 2], [1, 1, 0, 0]) == 50.0
    assert separation([0.1 + 0.2, 0.3], [1, 0]) == 0.0  # equal but for rounding: a tie
    for every in ([1, 1], [0, 0]):
        with pytest.raises(ValueError, match="High service gap and others"):
            separation([1, 2], every)


def _points(demand: float, no_car: float, car: float, capacity: float) -> dict[str, float]:
    return dict(zip(CAUSES, (demand, no_car, car, capacity), strict=True))


@pytest.mark.parametrize(
    ("points", "named"),
    [
        (_points(31, 5, 4, 12), "demand"),
        (_points(5, 10, 25, 12), "access_car"),
        (_points(5, 20, 3, 24.9), "access_no_car"),  # capacity is less than 5 points clearer
        (_points(5, 20, 22, 25), "access_car"),  # the clearer access
        (_points(5, 20, 3, 25), "capacity_in_reach"),  # exactly 5 points clearer
        (_points(5, 17.9, 3, 19), "capacity_in_reach"),  # that access does not reach 18
        (_points(18, 0, 0, 0), "demand"),
        (_points(17.9, 17.9, 0, 17.9), None),
    ],
)
def test_the_named_cause(points: dict[str, float], named: str | None) -> None:
    assert named_dependence(points) == named


def _one_unit(high: list[int], **values: list[float]) -> CauseDraws:
    """One unit with the given draws; a cause not given does not vary."""
    flat = np.ones((1, len(high)))
    given = {k: np.array([v], dtype=np.float64) for k, v in values.items()}
    return CauseDraws(("U",), {c: given.get(c, flat) for c in CAUSES}, 0.2 + 0.3 * np.array([high]))


def _statements(draws: CauseDraws) -> dict[str, dict[str, Any]]:
    return {r["cause"]: r for r in state_causes(draws, draws.states()[0])}


def test_a_high_gap_can_go_with_high_access() -> None:
    """More people reach the same facilities: the unit depends on access, not on low access."""
    rows = _statements(_one_unit([1, 1, 0, 0], access_car=[8, 7, 2, 1], demand=[1, 3, 2, 1]))
    assert rows["access_car"]["separation"] == 50.0
    assert [c for c in CAUSES if rows[c]["depends_on"]] == ["access_car"]
    # Demand: of the 4 pairs, 3 beats both, 1 loses to 2 and ties with 1: 2.5 / 4.
    assert rows["demand"]["separation"] == 12.5


def test_no_cause_reaches_the_limit() -> None:
    rows = _statements(_one_unit([1, 1, 0, 0], demand=[1, 3, 2, 1]))
    assert not any(r["depends_on"] for r in rows.values())
    assert rows["access_car"]["separation"] == 0.0


@pytest.mark.parametrize(("high", "count"), [([0, 0, 0], 0), ([1, 1, 1], 3)])
def test_no_dependence_when_all_draws_are_high_or_none(high: list[int], count: int) -> None:
    rows = _statements(_one_unit(high, demand=[1, 2, 3]))
    assert {r["high_draws"] for r in rows.values()} == {count}
    assert all(r["separation"] is None and not r["depends_on"] for r in rows.values())


def test_a_standing_difficulty_is_adverse_in_nine_draws_of_ten() -> None:
    """Three units of ten draws: the lowest third of all 30 is ten draws, nine or eight of A's."""
    no_car = np.arange(30.0).reshape(3, 10)
    no_car[[0, 1], [9, 0]] = no_car[[1, 0], [0, 9]]  # A and B exchange one draw
    car = no_car.copy()
    car[[0, 1], [8, 1]] = car[[1, 0], [1, 8]]  # and a second one
    flat = np.ones((3, 10))
    draws = CauseDraws(
        ("A", "B", "C"),
        {"demand": flat, "access_no_car": no_car, "access_car": car, "capacity_in_reach": -flat},
        np.full((3, 10), 0.2),
    )
    rows = {(r["unit_id"], r["cause"]): r for r in state_causes(draws, draws.states()[0])}
    assert rows["A", "access_no_car"]["adverse_share"] == 0.9
    assert rows["A", "access_no_car"]["standing_difficulty"] is True
    assert rows["A", "access_car"]["adverse_share"] == 0.8
    assert rows["A", "access_car"]["standing_difficulty"] is False
    assert rows["B", "access_no_car"]["adverse_share"] == 0.1


def test_every_cause_has_one_row_per_unit_and_the_draws_of_the_gap() -> None:
    zeros = np.zeros((2, 4))
    with pytest.raises(ValueError, match="gap ratio: shape"):
        CauseDraws(("U1",), dict.fromkeys(CAUSES, zeros), zeros)
    with pytest.raises(ValueError, match="demand: shape"):
        CauseDraws(("U1", "U2"), dict.fromkeys(CAUSES, zeros[:, :3]), zeros)


# --- The demo ----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def demo() -> ModelResult:
    """The current situation of demo package 1.0.0, 10,000 draws, seed 1."""
    config = {"n_samples": 10_000}
    return run_paper1_service_gap(packages.load("1.0.0"), None, config, 1, lambda _: None)


def test_the_areas_explanation_on_the_demo(demo: ModelResult) -> None:
    area = {
        (r["service_id"], r["cause"], r["cause_state"]): round(100 * r["area"], 1)
        for r in demo.tables["gap_explanations"]
        if (r["group_id"], r["gap_state"]) == ("ALL", "High")
    }
    assert area[DESK, "access_no_car", "low"] == 65.2
    assert area[DESK, "demand", "high"] == 48.4
    assert area[HOME_CARE, "capacity_in_reach", "low"] == 51.7
    assert area[HOME_CARE, "demand", "high"] == 51.4


def test_the_areas_shares_are_the_units_weighted_by_their_draws(demo: ModelResult) -> None:
    cells: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for r in demo.tables["gap_explanations"]:
        key = ("group_id", "service_id", "gap_state", "cause", "cause_state")
        cells.setdefault(tuple(r[k] for k in key), []).append(r)
    assert cells
    for rows in cells.values():
        n = sum(r["draws"] for r in rows)
        assert {r["area_draws"] for r in rows} == {n}
        assert rows[0]["area"] == pytest.approx(sum(r["unit"] * r["draws"] for r in rows) / n)


def _demo_statement(result: ModelResult, group: str, unit: str) -> tuple[list[str], Any]:
    rows = [
        r
        for r in result.tables["gap_statements"]
        if (r["group_id"], r["service_id"], r["unit_id"]) == (group, DESK, unit)
    ]
    assert [r["cause"] for r in rows] == list(CAUSES)
    named = [(r["cause"], round(r["separation"])) for r in rows if r["depends_on"]]
    assert len(named) <= 1
    return [r["cause"] for r in rows if r["standing_difficulty"]], named[0] if named else None


@pytest.mark.parametrize(
    ("group", "unit", "standing", "depends"),
    [
        ("ALL", "A1", ["access_no_car"], ("demand", 31)),
        ("ALL", "A3", [], ("demand", 47)),
        ("ALL", "A4", ["access_no_car", "access_car", "capacity_in_reach"], ("demand", 34)),
        ("G-OLD", "A3", [], ("demand", 45)),
    ],
)
def test_the_statements_on_the_demo(
    demo: ModelResult, group: str, unit: str, standing: list[str], depends: tuple[str, int]
) -> None:
    assert _demo_statement(demo, group, unit) == (standing, depends)


def test_no_dependence_where_every_draw_is_high_on_the_demo(demo: ModelResult) -> None:
    """Older people at the desk, A4."""
    assert _demo_statement(demo, "G-OLD", "A4")[1] is None
    (n,) = {
        (r["draws"], r["high_draws"])
        for r in demo.tables["gap_statements"]
        if (r["group_id"], r["service_id"], r["unit_id"]) == ("G-OLD", DESK, "A4")
    }
    assert n == (10_000, 10_000)


def test_the_run_records_the_limits_and_has_no_network(demo: ModelResult) -> None:
    diagnostics = demo.diagnostics["explanation"]
    assert diagnostics["statement_limits"] == {
        "version": STATEMENT_LIMITS.version,
        "standing_share": 0.9,
        "dependence_points": 18.0,
        "capacity_lead_points": 5.0,
    }
    assert diagnostics["gap_thresholds"] == [0.1, 0.3]
    assert len(diagnostics["explained"]) == 8  # 4 lenses x 2 services
    names = [*demo.tables, *demo.diagnostics, *(s.indicator for s in demo.samples)]
    assert not [n for n in names if "bbn" in n]
    stored = {"cause_access_no_car", "cause_access_car", "cause_capacity_in_reach", "gap_state"}
    assert stored <= {s.indicator for s in demo.samples}


def test_a_run_does_not_import_pgmpy() -> None:
    """The engine serves Papers 2 to 4 (ADR 0004): a Paper 1 run must not load it."""
    code = (
        "import sys\n"
        "from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap\n"
        "from tests.fixtures import packages\n"
        "area = packages.load('1.0.0')\n"
        "run_paper1_service_gap(area, None, {'n_samples': 50}, 1, lambda _: None)\n"
        "assert not [m for m in sys.modules if m.split('.')[0] == 'pgmpy']\n"
    )
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
