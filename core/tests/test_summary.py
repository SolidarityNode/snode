"""Summary statistics of samples and totals from samples (Spec 00 §5; ADR 0017)."""

from __future__ import annotations

import numpy as np
import pytest

from solidaritynode_core.model import (
    CellSamples,
    GroupId,
    IndicatorSpec,
    ModelResult,
    ResultCell,
    ServiceId,
    UnitId,
)
from solidaritynode_core.model.registry import STATIC_TIME
from solidaritynode_core.uncertainty import (
    DEFAULT_INTERVAL,
    check_interval,
    summarise,
    summarise_result,
    summarise_total,
    summarise_totals,
)
from solidaritynode_core.validation import run_diagnostic
from tests.fixtures import packages


def test_summarise_known_answers() -> None:
    s = summarise([1.0, 2.0, 3.0, 4.0, 100.0])
    assert s.mean == pytest.approx(22.0)
    assert s.median == 3.0
    assert s.low == pytest.approx(1.2)  # linear interpolation at the 5th percentile
    assert s.high == pytest.approx(80.8)
    assert s.interval == DEFAULT_INTERVAL
    assert s.n_samples == 5
    wide = summarise(np.arange(101.0), (0.25, 0.75))
    assert (wide.low, wide.median, wide.high) == (25.0, 50.0, 75.0)


def test_interval_levels_are_checked() -> None:
    assert check_interval([0.1, 0.9]) == (0.1, 0.9)
    for bad in ([0.5, 0.9], [0.1, 0.4], [0.0, 0.95], [0.05], [0.95, 0.05]):
        with pytest.raises(ValueError, match="interval"):
            check_interval(bad)
    with pytest.raises(ValueError, match="draws"):
        summarise([])


def test_totals_come_from_samples_not_from_medians() -> None:
    # Two skewed parts: the median of the total is not the sum of the medians.
    a = np.array([0.0, 0.0, 0.0, 10.0, 10.0])
    b = np.array([10.0, 10.0, 0.0, 0.0, 0.0])
    total = summarise_total([a, b])
    assert summarise(a).median + summarise(b).median == 0.0
    assert total.median == 10.0  # draws of the total: 10, 10, 0, 10, 10
    assert total.mean == pytest.approx(summarise(a).mean + summarise(b).mean)
    with pytest.raises(ValueError, match="same number of draws"):
        summarise_total([a, b[:3]])


def _result(samples: bool) -> ModelResult:
    u, g, s = UnitId("U"), GroupId("G"), ServiceId("S")
    return ModelResult(
        model_id="m",
        model_version="1",
        indicators=(
            IndicatorSpec("noise", "noise", "1", False, True),
            IndicatorSpec("time", "time", "min", True, False),
        ),
        cells=(
            ResultCell(u, g, s, STATIC_TIME, "noise", 99.0, 0.0, 1.0),
            ResultCell(u, g, s, STATIC_TIME, "time", 12.0, 12.0, 12.0),
            ResultCell(UnitId("V"), g, s, STATIC_TIME, "time", None, None, None),
        ),
        samples=(CellSamples(u, g, s, STATIC_TIME, "noise", np.array([1.0, 2.0, 6.0])),)
        if samples
        else (),
    )


def test_summarise_result_uses_samples_and_keeps_deterministic_values() -> None:
    noise, time, missing = summarise_result(_result(samples=True), (0.25, 0.75))
    assert noise.summary is not None
    assert (noise.summary.mean, noise.summary.median) == (3.0, 2.0)  # from samples, not 99
    assert (noise.summary.low, noise.summary.high) == (1.5, 4.0)
    assert time.summary is not None
    assert (time.summary.mean, time.summary.median, time.summary.low) == (12.0, 12.0, 12.0)
    assert time.summary.n_samples == 0
    assert missing.summary is None
    with pytest.raises(ValueError, match="no samples"):
        summarise_result(_result(samples=False))


def _totals_result() -> ModelResult:
    """Three units, two groups, one service; draws built so the known answers are exact."""
    g, all_, s, t = GroupId("G"), GroupId("all"), ServiceId("S"), STATIC_TIME
    draws = {
        # Skewed draws: each unit's interval is wide, but their joint draws compensate.
        ("A", "G"): [0.0, 0.0, 0.0, 10.0, 10.0],
        ("B", "G"): [10.0, 10.0, 0.0, 0.0, 0.0],
        ("C", "G"): [1.0, 1.0, 1.0, 1.0, 1.0],
        ("A", "all"): [2.0, 2.0, 2.0, 2.0, 2.0],
        ("B", "all"): [3.0, 3.0, 3.0, 3.0, 3.0],
    }
    cells = [
        ResultCell(UnitId(u), GroupId(grp), s, t, "demand", float(np.mean(v)), 0.0, 0.0)
        for (u, grp), v in draws.items()
    ]
    # Unit C has no value for all residents (not computable), and a share is never added.
    cells.append(ResultCell(UnitId("C"), all_, s, t, "demand", None, None, None))
    cells += [ResultCell(UnitId(u), g, s, t, "ratio", 0.5, 0.1, 0.9) for u in "ABC"]
    cells += [ResultCell(UnitId(u), g, s, t, "places", 4.0, 4.0, 4.0) for u in "ABC"]
    return ModelResult(
        model_id="m",
        model_version="1",
        indicators=(
            IndicatorSpec("demand", "demand", "units per week", False, True, additive=True),
            IndicatorSpec("ratio", "ratio", "share", False, True),
            IndicatorSpec("places", "places", "places", True, False, additive=True),
        ),
        cells=tuple(cells),
        samples=tuple(
            CellSamples(UnitId(u), GroupId(grp), s, t, "demand", np.array(v))
            for (u, grp), v in draws.items()
        )
        + tuple(
            CellSamples(UnitId(u), g, s, t, "ratio", np.array([0.1, 0.5, 0.5, 0.5, 0.9]))
            for u in "ABC"
        ),
    )


def test_totals_are_summed_draw_by_draw_per_group_and_service() -> None:
    """Known answer (#82, Spec 01 §4.5): the interval is not the sum of the units' intervals."""
    result = _totals_result()
    totals = {(t.indicator, t.group): t for t in summarise_totals(result, ["A", "B", "C"])}
    assert set(totals) == {("demand", "G"), ("demand", "all"), ("places", "G")}  # no ratio
    total = totals[("demand", "G")].summary
    assert total is not None
    # Draws of the total: 11, 11, 1, 11, 11.
    assert (total.median, total.mean, total.n_samples) == (11.0, 9.0, 5)
    assert total.low == pytest.approx(3.0)  # 5 % quantile of 1, 11, 11, 11, 11
    assert total.high == 11.0
    demand = [s for s in result.samples if s.group == "G" and s.indicator == "demand"]
    units = [summarise(s.values) for s in demand]
    assert sum(u.median for u in units) == 1.0  # adding medians would give 1, not 11
    assert sum(u.high for u in units) == pytest.approx(21.0)  # adding bounds: 21, not 11
    assert totals[("demand", "G")].units == ("A", "B", "C")
    places = totals[("places", "G")].summary
    assert places is not None
    assert (places.median, places.n_samples) == (12.0, 0)


def test_total_is_not_computable_when_a_unit_has_no_value() -> None:
    totals = {(t.indicator, t.group): t for t in summarise_totals(_totals_result(), "ABC")}
    missing = totals[("demand", "all")]
    assert missing.summary is None
    assert (missing.units, missing.missing_units) == (("A", "B"), ("C",))
    # Over the units that have a value, the total exists: 2 + 3 in every draw.
    only_ab = {t.group: t for t in summarise_totals(_totals_result(), ["A", "B"])}
    assert only_ab["all"].summary is not None
    assert only_ab["all"].summary.median == 5.0
    with pytest.raises(ValueError, match="at least one unit"):
        summarise_totals(_totals_result(), [])


@pytest.mark.skipif(not packages.PACKAGES.exists(), reason="packages not built")
def test_diagnostic_summary_matches_its_samples_and_its_own_values() -> None:
    """Known answer on demo package 1.0.0: the model's own mean and 5/95 % bounds are reproduced,
    and the median is the median of the same samples (the model itself is unchanged)."""
    result = run_diagnostic(packages.load("1.0.0"), None, {"n_samples": 200}, 3, lambda _: None)
    summaries = summarise_result(result)
    samples = {(s.unit, s.group, s.service, s.indicator): s.values for s in result.samples}
    noise = [c for c in summaries if c.cell.indicator == "diagnostic_noise"]
    assert noise
    for c in noise:
        assert c.summary is not None
        draws = samples[(c.cell.unit, c.cell.group, c.cell.service, c.cell.indicator)]
        assert c.summary.mean == pytest.approx(c.cell.value)
        assert c.summary.low == pytest.approx(c.cell.low)
        assert c.summary.high == pytest.approx(c.cell.high)
        assert c.summary.median == pytest.approx(float(np.median(draws)))
        assert c.summary.n_samples == 200
    walk = [c for c in summaries if c.cell.indicator == "travel_time_walk_min"]
    assert all(c.summary is None or c.summary.median == c.cell.value for c in walk)
