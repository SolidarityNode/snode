"""Joint Monte Carlo draws from the parameter set and the runner (Spec 01 R23, R24; KA-7).

KA-7 runs the 2SFCA of KA-2 with availability drawn uniform on [0.5, 1.0] (a test distribution,
given to the runner directly: it is not a family of the parameter set, ADR 0021).
"""

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np
import pytest

from solidaritynode_core.accessibility import ServiceTravel, T0Key, WhoTravels, access_weights
from solidaritynode_core.capacity import ALL_RESIDENTS, TwoStepAllocator, split_by_car_access
from solidaritynode_core.model import IndexedValues, TransportMode
from solidaritynode_core.model.notation import Dim
from solidaritynode_core.service_gap import service_gap
from solidaritynode_core.uncertainty import (
    MissingParameterError,
    ParameterDraws,
    ParameterRow,
    ParameterSetSampler,
    draw_row,
    run_monte_carlo,
    summarise,
)
from tests.fixtures import demo


def _demo_sampler() -> ParameterSetSampler:
    return ParameterSetSampler.from_csv(demo.read_csv("parameters/values.csv"))


# --- KA-7 -------------------------------------------------------------------------------------


class _UniformAvailability:
    """Test sampler: availability uniform on [0.5, 1.0] from the seed (KA-7 only)."""

    row = ParameterRow("availability", {}, "fixed", {"value": 0.75})

    def sample(self, n_samples: int, seed: int) -> ParameterDraws:
        draws = np.random.default_rng(seed).uniform(0.5, 1.0, n_samples)
        return ParameterDraws((self.row,), {self.row.label: draws}, n_samples, seed)


def _ka2_gap_ratio(inputs: ParameterDraws) -> Mapping[str, IndexedValues]:
    """KA-2: one facility of 100 × A, units at 0 and 30 min on foot, T₀ = 45."""
    availability = inputs.resolve("availability", facility="F", service="S")
    times = IndexedValues(
        np.array([[[0.0, math.inf]], [[30.0, math.inf]]]),
        {Dim.UNIT: ["U1", "U2"], Dim.FACILITY: ["F"], Dim.MODE: ["walk", "car"]},
        name="t",
    )
    weights = access_weights(
        times,
        groups=[ALL_RESIDENTS, "G"],
        services={"S": ServiceTravel(WhoTravels.RESIDENTS, 30)},
        t0={T0Key(TransportMode.WALK): 45.0, T0Key(TransportMode.CAR): 20.0},
        t0_staff={},
    )
    demand = IndexedValues(
        [[[100.0], [20.0]], [[100.0], [20.0]]],
        {Dim.UNIT: ["U1", "U2"], Dim.GROUP: [ALL_RESIDENTS, "G"], Dim.SERVICE: ["S"]},
        name="d",
    )
    shares = IndexedValues([0.0, 0.0], {Dim.GROUP: [ALL_RESIDENTS, "G"]}, name="a")
    capacity = IndexedValues(
        (100.0 * availability).reshape(1, 1, -1),
        {Dim.FACILITY: ["F"], Dim.SERVICE: ["S"], Dim.SAMPLE: list(range(inputs.n))},
        name="c",
    )
    by_class = split_by_car_access(demand, shares)
    allocation = TwoStepAllocator().allocate(capacity, by_class, weights)
    return {"gap_ratio": service_gap(by_class, allocation.supply).gap_ratio}


def test_ka7_monte_carlo_against_the_closed_form() -> None:
    """KA-7: U1 gap ratio = 1 − 0.669534 · A; mean 0.49785, 5 % 0.34720, 95 % 0.64849."""
    result = run_monte_carlo(_ka2_gap_ratio, _UniformAvailability(), n_samples=20_000, seed=7)
    draws = result.outputs["gap_ratio"].sel(unit="U1", group="G", service="S").to_numpy()
    summary = summarise(draws, interval=(0.05, 0.95))
    assert summary.mean == pytest.approx(0.49785, abs=0.003)
    assert summary.low == pytest.approx(0.34720, abs=0.004)
    assert summary.high == pytest.approx(0.64849, abs=0.004)
    # Draw by draw, the closed form holds exactly.
    a = result.inputs.resolve("availability", facility="F", service="S")
    np.testing.assert_allclose(draws, 1 - 0.669534 * a, atol=1e-6)


def test_same_seed_same_draws_and_outputs() -> None:
    first = run_monte_carlo(_ka2_gap_ratio, _UniformAvailability(), n_samples=500, seed=11)
    again = run_monte_carlo(_ka2_gap_ratio, _UniformAvailability(), n_samples=500, seed=11)
    other = run_monte_carlo(_ka2_gap_ratio, _UniformAvailability(), n_samples=500, seed=12)
    np.testing.assert_array_equal(
        first.outputs["gap_ratio"].to_numpy(), again.outputs["gap_ratio"].to_numpy()
    )
    assert not np.array_equal(
        first.outputs["gap_ratio"].to_numpy(), other.outputs["gap_ratio"].to_numpy()
    )


def test_outputs_need_the_sample_dimension() -> None:
    def no_samples(_: ParameterDraws) -> Mapping[str, IndexedValues]:
        return {"x": IndexedValues([1.0], {Dim.UNIT: ["U"]}, name="x")}

    with pytest.raises(ValueError, match="sample dimension"):
        run_monte_carlo(no_samples, _UniformAvailability(), n_samples=10, seed=1)


# --- The parameter set sampler on the demo ------------------------------------------------------


def test_demo_draws_are_reproducible_and_one_stream_per_row() -> None:
    sampler = _demo_sampler()
    first, again = sampler.sample(200, seed=3), sampler.sample(200, seed=3)
    for label, values in first.draws.items():
        np.testing.assert_array_equal(values, again.draws[label])
    # Removing one row leaves the draws of every other row unchanged.
    fewer = ParameterSetSampler(sampler.rows[1:]).sample(200, seed=3)
    for label, values in fewer.draws.items():
        np.testing.assert_array_equal(values, first.draws[label])


def test_demo_draws_stay_within_their_family() -> None:
    draws = _demo_sampler().sample(2_000, seed=5)
    for row in draws.rows:
        values = draws.draws[row.label]
        if row.family in ("pert", "triangular"):
            assert values.min() >= row.numbers["low"]
            assert values.max() <= row.numbers["high"]
        elif row.family == "beta":
            assert ((values > 0) & (values < 1)).all()
        elif row.family == "fixed":
            assert (values == row.numbers["value"]).all()
        else:
            assert (values > 0).all()


def test_pert_mean_and_lognormal_median() -> None:
    rng = np.random.default_rng(0)
    pert = ParameterRow("t0", {"mode": "walk"}, "pert", {"low": 20, "most_likely": 30, "high": 40})
    assert draw_row(pert, 50_000, rng).mean() == pytest.approx(30, abs=0.1)  # (20 + 4·30 + 40) / 6
    skewed = ParameterRow("t0", {"mode": "car"}, "pert", {"low": 20, "most_likely": 30, "high": 45})
    assert draw_row(skewed, 50_000, rng).mean() == pytest.approx(30.8333, abs=0.1)
    lognormal = ParameterRow(
        "productivity",
        {"service_id": "S", "component": "opening_hours"},
        "lognormal",
        {"median": 2.0, "gsd": 1.2},
    )
    assert np.median(draw_row(lognormal, 50_000, rng)) == pytest.approx(2.0, abs=0.02)


@pytest.mark.parametrize(
    ("parameter", "cell", "expected"),
    [
        # T₀: a group row before the mode row (R9).
        (
            "t0",
            {"mode": "walk", "group": "G-OLD", "service": "S-SD"},
            "t0|group_id=G-OLD|mode=walk",
        ),
        ("t0", {"mode": "walk", "group": "G-MOB", "service": "S-SD"}, "t0|mode=walk"),
        # Staff T₀ per mode and service.
        ("t0_staff", {"mode": "car", "service": "S-HC"}, "t0_staff|service_id=S-HC|mode=car"),
        # Availability: a facility row before the general row.
        ("availability", {"facility": "F2", "service": "S-SD"}, "availability|facility_id=F2"),
        ("availability", {"facility": "F1", "service": "S-SD"}, "availability"),
        # Car access: an area row for older people in M-A; the all-residents lens.
        (
            "car_access_share",
            {"group": "G-OLD", "unit": "A1", "municipality": "M-A"},
            "car_access_share|group_id=G-OLD|area_id=M-A",
        ),
        (
            "car_access_share",
            {"group": ALL_RESIDENTS, "unit": "B1", "municipality": "M-B"},
            "car_access_share|group_id=ALL",
        ),
    ],
)
def test_which_row_applies(parameter: str, cell: dict[str, str], expected: str) -> None:
    draws = _demo_sampler().sample(3, seed=1)
    row = draws.find(parameter, **cell)
    assert row is not None
    assert row.label == expected
    np.testing.assert_array_equal(draws.resolve(parameter, **cell), draws.draws[expected])


def test_a_group_never_falls_back_to_all_residents() -> None:
    """Older people in the buffer municipality M-B have no car-access row: not computed."""
    draws = _demo_sampler().sample(3, seed=1)
    assert draws.find("car_access_share", group="G-OLD", unit="B1", municipality="M-B") is None
    with pytest.raises(MissingParameterError, match="car_access_share: no row for group G-OLD"):
        draws.resolve("car_access_share", group="G-OLD", unit="B1", municipality="M-B")


def test_shared_rows_share_their_draws() -> None:
    """Joint draws (R23): every facility without its own row uses the same availability draws."""
    draws = _demo_sampler().sample(50, seed=9)
    f1 = draws.resolve("availability", facility="F1", service="S-HC")
    f3 = draws.resolve("availability", facility="F3", service="S-HC")
    assert f1 is f3


def test_input_table_for_storage() -> None:
    draws = _demo_sampler().sample(4, seed=2)
    table = draws.as_table()
    assert table.dims == (Dim.STATE, Dim.SAMPLE)
    assert len(table.labels(Dim.STATE)) == len(draws.rows)


def test_rows_are_checked() -> None:
    with pytest.raises(ValueError, match="unknown family"):
        ParameterRow("t0", {"mode": "walk"}, "uniform", {})
    with pytest.raises(ValueError, match="low <= most_likely"):
        ParameterRow("t0", {"mode": "walk"}, "pert", {"low": 30, "most_likely": 20, "high": 40})
    row = ParameterRow("t0", {"mode": "walk"}, "fixed", {"value": 30})
    with pytest.raises(ValueError, match="same key"):
        ParameterSetSampler((row, row))


def test_describe_row_gives_the_median_and_interval_of_one_row() -> None:
    """#120: the screen and the form say a row in numbers; the same row, the same words."""
    from solidaritynode_core.uncertainty import describe_row

    pert = {
        "parameter": "t0",
        "mode": "walk",
        "family": "pert",
        "low": "15",
        "most_likely": "20",
        "high": "25",
    }
    median, low, high = describe_row(pert)
    assert median == pytest.approx(20, abs=0.2)  # symmetric PERT: the median is the mode
    assert 15 < low < 18
    assert 22 < high < 25
    assert describe_row(pert) == (median, low, high)
    assert describe_row({"parameter": "t0", "mode": "walk", "family": "fixed", "value": "30"}) == (
        30.0,
        30.0,
        30.0,
    )
    with pytest.raises(ValueError, match="low <= most_likely <= high"):
        describe_row({**pert, "low": "30"})
