"""Draw-by-draw differences and the effect of a scenario (ADR 0017, "Differences"; R28; #43)."""

from __future__ import annotations

import numpy as np
import pytest

from solidaritynode_core.accessibility import coverage_category
from solidaritynode_core.model import (
    CapacityChange,
    CapacityChangeMode,
    CellSamples,
    Facility,
    FacilityId,
    GroupId,
    IndicatorSpec,
    ModelResult,
    NewFacility,
    ResultCell,
    Scenario,
    ScenarioId,
    ScenarioKind,
    ServiceId,
    StudyArea,
    UnitId,
)
from solidaritynode_core.model.entities import CapacityInputs
from solidaritynode_core.service_gap.paper1 import run_paper1_service_gap
from solidaritynode_core.uncertainty import (
    difference_of_shares,
    summarise,
    summarise_difference,
    summarise_differences,
    summarise_effects,
    summarise_total_effects,
)
from tests.fixtures import packages

GAP = IndicatorSpec("gap", "Gap", "h", False, True, better="lower", additive=True)
COUNT = IndicatorSpec("count", "Count", "count", True, False)


def test_the_example_of_adr_0017_gives_3_not_5() -> None:
    """Without 0, 4, 10 and with 3, 9, 10: differences 3, 5, 0; the medians differ by 5."""
    without, with_scenario = [0.0, 4.0, 10.0], [3.0, 9.0, 10.0]
    d = summarise_difference(with_scenario, without)
    assert d.median == 3.0
    assert summarise(with_scenario).median - summarise(without).median == 5.0
    # 5 % and 95 % quantiles of 0, 3, 5, by linear interpolation: 0.1 × 3 and 3 + 0.9 × 2.
    assert (d.low, d.high) == (pytest.approx(0.3), pytest.approx(4.8))
    assert d.changed_share == pytest.approx(2 / 3)


def test_identical_draws_give_0() -> None:
    values = np.random.default_rng(1).lognormal(size=200)
    d = summarise_difference(values, values.copy())
    assert (d.median, d.low, d.high, d.changed_share) == (0.0, 0.0, 0.0, 0.0)
    # Floating-point noise is not a change.
    noisy = summarise_difference(values + 1e-12, values)
    assert (noisy.median, noisy.low, noisy.high, noisy.changed_share) == (0.0, 0.0, 0.0, 0.0)


def test_a_constant_shift_gives_the_shift() -> None:
    values = np.random.default_rng(1).lognormal(size=200)
    d = summarise_difference(values + 2.5, values)
    assert (d.median, d.low, d.high) == tuple([pytest.approx(2.5)] * 3)
    assert d.changed_share == 1.0


def test_a_value_that_changes_in_fewer_than_half_of_the_draws_is_changed() -> None:
    """3 of 100 draws: median and interval are 0, and the share still says that it changes."""
    without = np.ones(100)
    with_scenario = without.copy()
    with_scenario[:3] = 2.0
    d = summarise_difference(with_scenario, without)
    assert (d.median, d.low, d.high) == (0.0, 0.0, 0.0)
    assert d.changed_share == 0.03


def test_the_draws_must_be_the_same() -> None:
    with pytest.raises(ValueError, match="same draws"):
        summarise_difference([1.0, 2.0], [1.0])


def test_many_values_at_once_equal_one_by_one() -> None:
    rng = np.random.default_rng(3)
    after, before = rng.normal(size=(4, 101)), rng.normal(size=(4, 101))
    before[2, 5] = np.nan
    rows = summarise_differences(after, before, (0.1, 0.8))
    assert rows[2] is None
    for i in (0, 1, 3):
        assert rows[i] == summarise_difference(after[i], before[i], (0.1, 0.8))


def test_a_probability_is_the_difference_of_two_shares() -> None:
    """High in 1 of 4 draws without and 2 of 4 with: +25 points; draw by draw it would be 0."""
    without, with_scenario = [1, 0, 0, 0], [1, 1, 0, 0]
    assert difference_of_shares(np.mean(with_scenario), np.mean(without)) == 0.25
    assert summarise_difference(with_scenario, without).median == 0.0
    assert difference_of_shares(None, 0.5) is None
    assert difference_of_shares(0.1 + 0.2, 0.3) == 0.0


def _samples(values: dict[str, list[float]]) -> tuple[CellSamples, ...]:
    return tuple(
        CellSamples(UnitId(u), GroupId("G"), ServiceId("S"), "static", "gap", np.asarray(v))
        for u, v in values.items()
    )


def _result(
    after: dict[str, list[float]], before: dict[str, list[float]] | None, **extra: float
) -> ModelResult:
    def cell(u: str, indicator: str, value: float, baseline: float | None = None) -> ResultCell:
        return ResultCell(
            UnitId(u),
            GroupId("G"),
            ServiceId("S"),
            "static",
            indicator,
            value,
            value,
            value,
            baseline,
        )

    cells = [cell(u, "gap", float(np.mean(v))) for u, v in after.items()]
    if extra:
        cells.append(cell("U1", "count", extra["value"], extra["baseline"]))
    return ModelResult(
        "m",
        "1",
        (GAP, COUNT),
        tuple(cells),
        _samples(after),
        without=_samples(before) if before is not None else None,
    )


def test_a_total_is_summed_in_each_draw_before_the_difference() -> None:
    """Units 0, 4, 10 → 3, 9, 10 and 5, 0, 0 → 5, 2, 9: totals 5, 4, 10 → 8, 11, 19."""
    result = _result({"U1": [3, 9, 10], "U2": [5, 2, 9]}, {"U1": [0, 4, 10], "U2": [5, 0, 0]})
    (total,) = summarise_total_effects(result, [UnitId("U1"), UnitId("U2")])
    assert total.total.summary is not None
    assert total.without is not None
    assert total.difference is not None
    assert (total.total.summary.median, total.without.median) == (11.0, 5.0)
    # Differences 3, 7, 9: median 7. The unit medians, 3 and 2, would add up to 5.
    assert total.difference.median == 7.0
    assert total.difference.changed_share == 1.0
    units = {str(s.cell.unit): e.difference for s, e in summarise_effects(result)}
    assert units["U1"] is not None
    assert units["U2"] is not None
    assert (units["U1"].median, units["U2"].median) == (3.0, 2.0)


def test_a_deterministic_difference_is_exact() -> None:
    result = _result({"U1": [1, 2]}, {"U1": [1, 2]}, value=66.5, baseline=30.0)
    effect = summarise_effects(result)[1][1]
    assert effect.difference is not None
    assert (effect.difference.median, effect.difference.n_samples) == (36.5, 0)


def test_a_cell_without_a_value_on_one_side_has_no_difference() -> None:
    result = _result({"U1": [1, 2], "U2": [1, 2]}, {"U1": [1, np.nan]})
    assert all(e.difference is None and e.without is None for _, e in summarise_effects(result))


def test_a_result_without_the_current_situation_has_no_effects() -> None:
    with pytest.raises(ValueError, match="current situation"):
        summarise_effects(_result({"U1": [1, 2]}, None))


# --- the Paper 1 model ----------------------------------------------------------------------

needs_packages = pytest.mark.skipif(not packages.PACKAGES.exists(), reason="packages not built")
HC, SD = ServiceId("S-HC"), ServiceId("S-SD")
STAFF = CapacityChange(FacilityId("F1"), HC, "staff", CapacityChangeMode.ABSOLUTE, 1)
DESK = NewFacility(
    Facility(
        FacilityId("F-NEW"),
        "New desk",
        "service_desk",
        frozenset({SD}),
        capacity={
            SD: CapacityInputs(
                places=5,
                staff_hours=60,
                opening_hours=40,
                sources={
                    "places": "expert",
                    "staff_hours": "expert",
                    "opening_hours": "regulatory",
                },
            )
        },
    ),
    node_id="N-A5",
)


def _scenario(*interventions: object) -> Scenario:
    return Scenario(
        id=ScenarioId("s"),
        name="s",
        kind=ScenarioKind.COUNTERFACTUAL,
        interventions=interventions,  # type: ignore[arg-type]
    )


@pytest.fixture(scope="module")
def area() -> StudyArea:
    return packages.load("1.0.0")


def _run(area: StudyArea, scenario: Scenario | None, **config: object) -> ModelResult:
    return run_paper1_service_gap(area, scenario, {"n_samples": 60, **config}, 7, lambda _: None)


def _key(s: CellSamples) -> tuple[str, ...]:
    return (s.unit, s.group, s.service, s.time, s.indicator)


@needs_packages
@pytest.mark.parametrize("w_form", ["gaussian", "cutoff"])
@pytest.mark.parametrize("change", [STAFF, DESK])
def test_the_values_without_the_scenario_are_those_of_a_baseline_run(
    area: StudyArea, change: object, w_form: str
) -> None:
    baseline = _run(area, None, w_form=w_form)
    result = _run(area, _scenario(change), w_form=w_form)
    assert baseline.without is None
    assert result.without is not None
    reported = {i.id for i in result.indicators}
    of_baseline = {_key(s): s.values for s in baseline.samples if s.indicator in reported}
    assert {_key(s) for s in result.without} == set(of_baseline)
    assert {_key(s) for s in result.samples if s.indicator in reported} == set(of_baseline)
    for s in result.without:
        assert np.array_equal(s.values, of_baseline[_key(s)], equal_nan=True), _key(s)


@needs_packages
def test_a_scenario_without_changes_has_differences_of_0(area: StudyArea) -> None:
    result = _run(area, _scenario())
    effects = [e.difference for _, e in summarise_effects(result)]
    assert effects
    for d in effects:
        assert d is not None
        assert (d.median, d.low, d.high, d.changed_share) == (0.0, 0.0, 0.0, 0.0)
    assert result.tables["effect_shares"]
    assert all(r["difference"] == 0 for r in result.tables["effect_shares"])
    for r in result.tables["effect_facilities"]:
        assert (r["difference_median"], r["changed_share"]) == (0.0, 0.0)


@needs_packages
def test_the_difference_of_supply_is_the_change_the_causes_share(area: StudyArea) -> None:
    """OQ-60: the causes of a change add up to the same draw-by-draw change of the supply."""
    result = _run(area, _scenario(STAFF))
    causes = {
        (r["unit_id"], r["group_id"], r["service_id"]): r
        for r in result.tables["change_causes"]
        if r["car_access_class"] == "total"
    }
    supply = [(s.cell, e) for s, e in summarise_effects(result) if s.cell.indicator == "supply"]
    assert len(supply) == len(causes)
    for cell, effect in supply:
        row = causes[(cell.unit, cell.group, cell.service)]
        assert effect.difference is not None
        assert effect.difference.median == pytest.approx(row["change_median"], abs=1e-8)
        assert effect.difference.low == pytest.approx(row["change_low"], abs=1e-8)
        assert effect.difference.high == pytest.approx(row["change_high"], abs=1e-8)


@needs_packages
def test_shares_of_draws_with_and_without_the_scenario(area: StudyArea) -> None:
    baseline, result = _run(area, None), _run(area, _scenario(STAFF))
    before = {_key(s): s.values for s in baseline.samples}
    after = {_key(s): s.values for s in result.samples}
    rows = result.tables["effect_shares"]
    high = [r for r in rows if (r["indicator"], r["state"]) == ("service_gap_state", "High")]
    assert high
    for r in high:
        cell = (r["unit_id"], r["group_id"], r["service_id"], "static", "service_gap_ratio")
        shares = [float(np.mean(v[cell] > 0.30)) for v in (after, before)]
        assert (r["share"], r["without"]) == tuple(pytest.approx(s) for s in shares)
        assert r["difference"] == pytest.approx(shares[0] - shares[1])
    assert any(r["difference"] < 0 for r in high)
    staff = [r for r in rows if r["indicator"] == "accessibility_staff"]
    assert staff
    for r in staff:
        cell = (r["unit_id"], r["group_id"], r["service_id"], "static", r["indicator"])
        category = coverage_category(before[cell])
        assert category is not None
        assert r["without"] in category.shares


@needs_packages
def test_the_coverage_of_a_facility_with_and_without_the_scenario(area: StudyArea) -> None:
    baseline, result = _run(area, None), _run(area, _scenario(DESK))
    before = {(r["facility_id"], r["service_id"]): r for r in baseline.tables["facility_coverage"]}
    rows = {(r["facility_id"], r["service_id"]): r for r in result.tables["effect_facilities"]}
    new = rows.pop(("F-NEW", "S-SD"))
    assert (new["without_median"], new["difference_median"], new["changed_share"]) == (None,) * 3
    assert rows.keys() == before.keys()
    for key, r in rows.items():
        assert r["without_median"] == pytest.approx(before[key]["median"])
        assert (r["without_low"], r["without_high"]) == (before[key]["low"], before[key]["high"])
        # Each facility competes for its own demand, which is not redistributed (OQ-2).
        assert r["changed_share"] == 0.0
    # One more person for 4: 25 % more hours, so 25 % more coverage in every draw.
    staff = _run(area, _scenario(STAFF)).tables["effect_facilities"]
    f1 = next(r for r in staff if (r["facility_id"], r["service_id"]) == ("F1", "S-HC"))
    assert f1["difference_median"] == pytest.approx(0.25 * f1["without_median"])
    assert f1["changed_share"] == 1.0
