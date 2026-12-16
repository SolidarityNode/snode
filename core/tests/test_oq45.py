"""Uncertainty of estimates, expert widening and dependent draws (OQ-45 as amended; #234).

Known answers: an expert row 0.7 / 0.8 / 0.9 is drawn as PERT 0.56 / 0.8 / 1.04 with the default
factor and as written with factor 1; an expert facility input is drawn within ±50 % 90 % of the
time; inputs from a source are exact; group and all-residents rows share a quantile; the general
availability row is one draw for all facilities.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from scipy import stats

from solidaritynode_core.model import (
    CapacityInputs,
    Facility,
    FacilityId,
    NewFacility,
    Scenario,
    ScenarioId,
    ScenarioKind,
    ServiceId,
    StudyArea,
)
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from solidaritynode_core.uncertainty import (
    ParameterSetSampler,
    describe_row,
    expert_sigma,
    quantile_row,
    widen_expert_row,
)
from solidaritynode_core.uncertainty.sampling import ParameterRow, draw_row
from tests.fixtures import packages

COLUMNS = ("low", "most_likely", "high", "alpha", "beta", "median", "gsd", "value")


def _csv(parameter: str, family: str, level: str = "", **cols: object) -> dict[str, str]:
    row = {c: "" for c in ("group_id", "service_id", "mode", "component", "area_id")}
    row.update({c: "" for c in ("facility_id", "zone_type", *COLUMNS)})
    row.update(parameter=parameter, family=family, source_level=level)
    row.update({k: str(v) for k, v in cols.items()})
    return row


def test_an_expert_range_is_widened_at_the_draw() -> None:
    """OQ-45 point 4: 0.7 / 0.8 / 0.9 becomes 0.56 / 0.8 / 1.04 with factor 2.4."""
    expert = ParameterRow.from_csv(
        _csv("productivity", "pert", "expert", low=0.7, most_likely=0.8, high=0.9)
    )
    assert expert.expert
    widened = widen_expert_row(expert, 2.4)
    assert widened.numbers["low"] == pytest.approx(0.56)
    assert widened.numbers["high"] == pytest.approx(1.04)
    assert widen_expert_row(expert, 1.0) is expert  # factor 1: drawn as written
    # A share is clipped at 1; a row that is not an expert's is never widened.
    share = ParameterRow.from_csv(
        _csv("availability", "pert", "expert", low=0.8, most_likely=0.9, high=0.95)
    )
    assert widen_expert_row(share, 2.4).numbers["high"] == 1.0
    regulatory = ParameterRow.from_csv(
        _csv("productivity", "pert", "regulatory", low=0.7, most_likely=0.8, high=0.9)
    )
    assert widen_expert_row(regulatory, 2.4) is regulatory


def test_the_sampler_applies_the_sets_factor_and_stores_what_was_said() -> None:
    rows = [
        _csv(
            "productivity",
            "pert",
            "expert",
            service_id="S",
            component="staff_hours",
            low=0.7,
            most_likely=0.8,
            high=0.9,
        ),
        _csv("expert_widening", "fixed", value=2.4),
    ]
    draws = ParameterSetSampler.from_csv(rows).sample(20_000, 1)
    values = draws.resolve("productivity", service="S", component="staff_hours")
    assert values.min() == pytest.approx(0.56, abs=0.02)
    assert values.max() == pytest.approx(1.04, abs=0.02)
    assert (draws.widening, draws.widening_default) == (2.4, False)
    without = ParameterSetSampler.from_csv(rows[:1]).sample(20_000, 1)
    plain = without.resolve("productivity", service="S", component="staff_hours")
    assert plain.min() >= 0.7
    assert plain.max() <= 0.9
    assert (without.widening, without.widening_default) == (1.0, True)
    # The page describes the row as it is drawn.
    _, low, high = describe_row(rows[0], widening=2.4)
    assert low < 0.7
    assert high > 0.9
    with pytest.raises(ValueError, match="must be fixed"):
        ParameterSetSampler.from_csv(
            [_csv("expert_widening", "pert", low=2, most_likely=2.4, high=3)]
        ).sample(10, 1)


def test_an_expert_input_is_within_fifty_percent_ninety_percent_of_the_time() -> None:
    sigma = expert_sigma(0.5)
    factor = np.random.default_rng(3).lognormal(0.0, sigma, 200_000)
    inside = np.mean(np.abs(factor - 1.0) <= 0.5)
    assert inside == pytest.approx(0.90, abs=0.005)  # tolerance: 0.5 point
    assert np.median(factor) == pytest.approx(1.0, abs=0.01)


def test_group_and_all_residents_share_their_quantile() -> None:
    """OQ-45 point 6: rank correlation 1, and a group above all residents becomes rare."""
    all_rate = _csv("demand_rate", "beta", group_id="ALL", service_id="S", alpha=6, beta=994)
    group_rate = _csv(
        "demand_rate",
        "pert",
        group_id="G",
        service_id="S",
        low=0.005,
        most_likely=0.012,
        high=0.02,
    )
    n = 20_000
    draws = ParameterSetSampler.from_csv([all_rate, group_rate]).sample(n, 5)
    a = draws.resolve("demand_rate", group="ALL", service="S")
    g = draws.resolve("demand_rate", group="G", service="S")
    assert stats.spearmanr(a, g).statistic == pytest.approx(1.0)
    # A unit where the group is 20 % of residents: the group's demand exceeds all residents'
    # when 0.2 · r_g > r_all. Independent draws (one stream per row) against shared ones.
    rng = np.random.default_rng(5)
    independent = np.mean(
        0.2 * draw_row(ParameterRow.from_csv(group_rate), n, rng)
        > draw_row(ParameterRow.from_csv(all_rate), n, rng)
    )
    shared = np.mean(0.2 * g > a)
    assert independent > 0.03  # about 5 % of draws with independent rows
    assert shared < independent / 10
    # The inverse distribution function matches the family at the same quantile.
    u = np.array([0.05, 0.5, 0.95])
    row = ParameterRow.from_csv(all_rate)
    assert quantile_row(row, u) == pytest.approx(stats.beta.ppf(u, 6, 994))


@pytest.fixture(scope="module")
def area() -> StudyArea:
    return packages.load("1.0.0")


def _desk(sources: dict[str, str]) -> Scenario:
    desk = NewFacility(
        Facility(
            FacilityId("F-NEW"),
            "New desk",
            "service_desk",
            frozenset({ServiceId("S-SD")}),
            capacity={
                ServiceId("S-SD"): CapacityInputs(
                    places=5, staff=2, staff_hours=60, opening_hours=40, sources=sources
                )
            },
        ),
        node_id="N-A5",
    )
    return Scenario(ScenarioId("d"), "d", ScenarioKind.COUNTERFACTUAL, interventions=(desk,))


def test_expert_inputs_are_drawn_and_source_data_are_exact(area: StudyArea) -> None:
    run = run_paper1_service_gap(
        area,
        _desk({"places": "expert", "staff_hours": "expert", "opening_hours": "regulatory"}),
        {"n_samples": 200},
        1,
        lambda _: None,
    )
    estimated = run.diagnostics["estimated_inputs"]
    assert {(e["facility_id"], e["input"], e["drawn"]) for e in estimated} == {
        ("F-NEW", "staff_hours", True),  # the desk uses staff hours and opening hours
    }
    # Without the width row an expert input is used as given, and the run says so.
    rows = [r for r in area.paper1.parameter_rows if r["parameter"] != "width_expert"]
    paper1 = dataclasses.replace(area.paper1, parameter_rows=rows)
    no_width = dataclasses.replace(area, paper1=paper1)
    run = run_paper1_service_gap(
        no_width,
        _desk({"places": "expert", "staff_hours": "expert", "opening_hours": "regulatory"}),
        {"n_samples": 50},
        1,
        lambda _: None,
    )
    assert [e["drawn"] for e in run.diagnostics["estimated_inputs"]] == [False]


def test_the_general_availability_is_one_draw_for_all_facilities(area: StudyArea) -> None:
    """OQ-45 point 7: facilities without a row of their own share the general row's draw."""
    draws = ParameterSetSampler.from_csv(area.paper1.parameter_rows).sample(100, 2)
    f1 = draws.resolve("availability", facility="F1", service="S-HC")
    f3 = draws.resolve("availability", facility="F3", service="S-HC")
    f2 = draws.resolve("availability", facility="F2", service="S-SD")
    assert f1 is f3
    assert not np.array_equal(f1, f2)  # F2 has a row of its own


def test_most_likely_values_and_the_import_check() -> None:
    """OQ-45 point 6: a group whose demand exceeds all residents' at the most likely values."""
    from solidaritynode_core.demand import UnitPopulation, groups_above_all, most_likely

    assert most_likely(ParameterRow.from_csv(_csv("demand_rate", "beta", alpha=6, beta=994))) == (
        pytest.approx(5 / 998)
    )
    assert most_likely(
        ParameterRow.from_csv(_csv("t0", "lognormal", median=20, gsd=1.2))
    ) == pytest.approx(20 * np.exp(-(np.log(1.2) ** 2)))
    rows = [
        ParameterRow.from_csv(r)
        for r in (
            _csv("demand_rate", "fixed", group_id="ALL", service_id="S", value=0.01),
            _csv("demand_rate", "fixed", group_id="G", service_id="S", value=0.06),
            _csv("intensity", "fixed", group_id="ALL", service_id="S", value=2),
            _csv("intensity", "fixed", group_id="G", service_id="S", value=2),
        )
    ]
    units = [
        UnitPopulation("U1", None, 1000, {"G": 200}),  # 200 · 0.06 · 2 = 24 > 1000 · 0.01 · 2 = 20
        UnitPopulation("U2", None, 1000, {"G": 100}),  # 12 < 20
    ]
    found = groups_above_all(rows, units, ["S"])
    assert [(f.unit, f.group, f.group_demand, f.all_demand) for f in found] == [
        ("U1", "G", pytest.approx(24.0), pytest.approx(20.0))
    ]
    # A group without its rows is not computed, so it is not checked.
    assert groups_above_all(rows[:1] + rows[2:3], units, ["S"]) == []
