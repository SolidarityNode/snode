"""The what-if guide of the area on demo package 1.0.0 (#322; Spec 01 §4.5; OQ-61).

Known answer (maintainer, 2026-12-26): all residents, social services desk, 10,000 draws. Setting
capacity in reach high gives a High gap with probability about 15 %; where it *is* high, the gap
is High in about 9 %. High capacity in reach goes with good access, so observing it overstates
what a change of capacity alone would give. All values are synthetic.
"""

from __future__ import annotations

from typing import Any

import pytest

from solidaritynode_core.service_gap.bbn import CAUSES, GAP_STATES, NODE_STATES
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from tests.fixtures import packages


@pytest.fixture(scope="module")
def tables() -> dict[str, Any]:
    area = packages.load("1.0.0")
    result = run_paper1_service_gap(area, None, {"n_samples": 10_000}, 1, lambda _: None)
    assert result.diagnostics["bbn"]["what_if"]["never_drawn_limit"] == 0.05
    return dict(result.tables)


def _high_if_set(tables: dict[str, Any], state: str) -> dict[str, Any]:
    (row,) = (
        r
        for r in tables["bbn_what_if"]
        if (r["group_id"], r["service_id"], r["cause"], r["cause_state"], r["gap_state"])
        == ("ALL", "S-SD", "capacity_in_reach", state, "High")
    )
    return dict(row)


def _high_where_observed(tables: dict[str, Any], state: str) -> float:
    """``P(High | capacity in reach = state)`` from the learned tables, by the joint product."""
    cpts = {
        (r["node"], r["parents"], r["state"]): r["probability"]
        for r in tables["bbn_cpts"]
        if (r["group_id"], r["service_id"]) == ("ALL", "S-SD")
    }
    high = total = 0.0
    for d in NODE_STATES:
        for n in NODE_STATES:
            for c in NODE_STATES:
                access = f"access_no_car={n}; access_car={c}"
                weight = (
                    cpts["demand", "", d]
                    * cpts["access_no_car", "", n]
                    * cpts["access_car", f"access_no_car={n}", c]
                    * cpts["capacity_in_reach", access, state]
                )
                parents = f"demand={d}; {access}; capacity_in_reach={state}"
                total += weight
                high += weight * cpts["service_gap_state", parents, "High"]
    return high / total


def test_setting_capacity_in_reach_high_differs_from_observing_it(tables: dict[str, Any]) -> None:
    answer = _high_if_set(tables, "high")
    assert answer["probability"] == pytest.approx(0.15, abs=0.015)
    assert answer["without"] == pytest.approx(0.35, abs=0.015)
    assert answer["accurate"]
    assert _high_where_observed(tables, "high") == pytest.approx(0.09, abs=0.01)
    assert _high_if_set(tables, "low")["probability"] == pytest.approx(0.50, abs=0.02)


def test_every_answer_is_a_distribution_with_its_mark(tables: dict[str, Any]) -> None:
    rows = tables["bbn_what_if"]
    # 4 lenses x 2 services x 4 causes x 3 states: every state is seen on the demo.
    assert len(rows) == 4 * 2 * len(CAUSES) * len(NODE_STATES) * len(GAP_STATES)
    totals: dict[tuple[str, ...], float] = {}
    for r in rows:
        key = (r["group_id"], r["service_id"], r["cause"], r["cause_state"])
        totals[key] = totals.get(key, 0.0) + r["probability"]
        assert r["accurate"] == (r["never_drawn_share"] <= 0.05)
    assert all(t == pytest.approx(1.0) for t in totals.values())


def test_access_with_a_car_cannot_be_set_where_the_staff_travel(tables: dict[str, Any]) -> None:
    """Home care: both accesses are the staff's (R12), so 2/3 of the weight was never drawn."""
    rows = tables["bbn_what_if"]
    reasons = {(r["service_id"], r["cause"]) for r in rows if r["cannot_set"] == "staff_travel"}
    assert reasons == {("S-HC", "access_car")}
    for r in rows:
        if (r["service_id"], r["cause"]) == ("S-HC", "access_car"):
            assert r["cannot_set"] == "staff_travel"
            assert not r["accurate"]
            assert r["never_drawn_share"] == pytest.approx(2 / 3, abs=0.01)
        elif (r["service_id"], r["cause"]) == ("S-HC", "access_no_car"):
            assert r["accurate"]  # it moves both accesses: a valid question
