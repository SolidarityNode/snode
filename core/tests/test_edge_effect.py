"""Edge-effect test: is the buffer enough? (#198; Spec 01 R3a; OQ-28 decision 3).

The current situation is computed again with 3/4 of the buffer limit, on the same draws. Per
service, the municipality's gap ratio for all residents: sufficient when the medians differ by
less than 1/10 of the width of the 90 % interval at the full limit (decided 2026-12-16).
Synthetic demo data (DP-001, DP-002).
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from solidaritynode_core.model import StudyArea, UnitId
from solidaritynode_core.service_gap.paper1 import (
    _municipality_ratio,
    _smaller_buffer,
    run_paper1_service_gap,
)
from tests.fixtures import packages

pytestmark = pytest.mark.skipif(not packages.PACKAGES.exists(), reason="packages not built")
CONFIG = {"n_samples": 300}


@pytest.fixture(scope="module")
def area() -> StudyArea:
    return packages.load("1.0.0")


def _with_limit(area: StudyArea, limit: float | None) -> StudyArea:
    assert area.paper1 is not None
    return dataclasses.replace(
        area, paper1=dataclasses.replace(area.paper1, buffer_limit_min=limit)
    )


def test_the_smaller_buffer_follows_the_travel_time_rule(area: StudyArea) -> None:
    """At 6 min only B2 of the neighbour is within reach; core units and facilities stay."""
    smaller = _smaller_buffer(area, 6.0)
    assert {str(u.id) for u in smaller.units} == {"A1", "A2", "A3", "A4", "A5", "A6", "B2"}
    assert {str(f.id) for f in smaller.facilities} == {"F1", "F2", "F3"}
    assert UnitId("B1") not in smaller.unit_roles


def test_known_answer_from_two_runs(area: StudyArea) -> None:
    """With an 8-minute limit the test reruns at 6 minutes without B1; its numbers are the
    medians and the interval of the two runs, computed here independently."""
    result = run_paper1_service_gap(_with_limit(area, 8.0), None, CONFIG, 1, lambda _: None)
    rows = {r["service_id"]: r for r in result.tables["edge_effect_test"]}
    full = run_paper1_service_gap(_with_limit(area, None), None, CONFIG, 1, lambda _: None)
    small = run_paper1_service_gap(
        _with_limit(_smaller_buffer(area, 6.0), None), None, CONFIG, 1, lambda _: None
    )
    core = [str(u.id) for u in area.core_units]
    a, b = _municipality_ratio(full.samples, core), _municipality_ratio(small.samples, core)
    assert set(rows) == {"S-HC", "S-SD"}
    for service, row in rows.items():
        x, y = a[service][np.isfinite(a[service])], b[service][np.isfinite(b[service])]
        low, median, high = np.quantile(x, [0.05, 0.5, 0.95])
        assert row["median"] == pytest.approx(median)
        assert row["median_smaller"] == pytest.approx(np.median(y))
        assert row["threshold"] == pytest.approx(0.1 * (high - low))
        assert row["sufficient"] == (abs(median - np.median(y)) < 0.1 * (high - low))
        assert (row["units"], row["units_smaller"]) == (8, 7)
    summary = result.diagnostics["edge_effect_test"]
    assert summary["smaller_limit_min"] == 6.0
    assert summary["services_not_sufficient"] == [s for s, r in rows.items() if not r["sufficient"]]


def test_on_the_demo_the_buffer_is_sufficient(area: StudyArea) -> None:
    """At 45 and 33.75 minutes the buffer holds the same units: the difference is 0."""
    result = run_paper1_service_gap(_with_limit(area, 45.0), None, CONFIG, 1, lambda _: None)
    assert result.diagnostics["edge_effect_test"]["sufficient"] is True
    assert all(r["difference"] == 0.0 for r in result.tables["edge_effect_test"])
    # Without a limit in the package, and for scenarios, there is no test.
    plain = run_paper1_service_gap(_with_limit(area, None), None, CONFIG, 1, lambda _: None)
    assert "edge_effect_test" not in plain.tables


def test_a_scenario_without_changes_is_the_current_situation(area: StudyArea) -> None:
    """The baseline run passes an empty scenario: it gets the test, and no change causes."""
    from solidaritynode_core.model import Scenario, ScenarioId, ScenarioKind

    empty = Scenario(ScenarioId("b"), "Baseline", ScenarioKind.COUNTERFACTUAL)
    result = run_paper1_service_gap(_with_limit(area, 45.0), empty, CONFIG, 1, lambda _: None)
    assert "edge_effect_test" in result.tables
    assert "change_causes" not in result.tables
