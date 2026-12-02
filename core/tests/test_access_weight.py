"""Access weight w(T): known answers KA-1 and properties (Spec 01 §4.3, §9 KA-1; OQ-3, OQ-36)."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import numpy.typing as npt
import pytest

from solidaritynode_core.accessibility import cutoff_weight, gaussian_weight

Weight = Callable[[npt.ArrayLike, npt.ArrayLike], npt.NDArray[np.float64]]

# --- KA-1 known answers (Spec 01 §9) ------------------------------------------------------


def test_ka1_gaussian_end_points() -> None:
    assert gaussian_weight(0.0, 45.0) == pytest.approx(1.0)
    assert gaussian_weight(45.0, 45.0) == pytest.approx(0.0, abs=1e-15)
    assert gaussian_weight(60.0, 45.0) == 0.0


def test_ka1_gaussian_half_at_about_two_thirds_of_t0() -> None:
    assert gaussian_weight(0.66 * 45.0, 45.0) == pytest.approx(0.50, abs=0.01)


def test_ka1_demo_a1_to_f1_on_foot() -> None:
    # Demo: unit A1 is 30 min on foot from facility F1, walking T₀ = 45 min.
    assert gaussian_weight(30.0, 45.0) == pytest.approx(0.49358, abs=5e-6)


def test_ka1_speed_t0_equivalence() -> None:
    # Speed 0.8: either 30 / 0.8 = 37.5 min with T₀ = 45, or 30 min with T₀ = 0.8 · 45 = 36 (OQ-36).
    slower_time = gaussian_weight(37.5, 45.0)
    smaller_t0 = gaussian_weight(30.0, 36.0)
    assert slower_time == pytest.approx(0.25445, abs=5e-6)
    assert smaller_t0 == pytest.approx(slower_time, rel=1e-12)


def test_ka1_plain_cutoff() -> None:
    np.testing.assert_array_equal(cutoff_weight([0.0, 30.0, 45.0, 60.0], 45.0), [1, 1, 1, 0])


# --- Properties ---------------------------------------------------------------------------


@pytest.fixture
def times() -> npt.NDArray[np.float64]:
    rng = np.random.default_rng(65)
    return np.sort(rng.uniform(0.0, 120.0, size=500))


@pytest.mark.parametrize("t0", [5.0, 20.0, 45.0, 90.0])
def test_gaussian_is_in_unit_interval_and_non_increasing(
    times: npt.NDArray[np.float64], t0: float
) -> None:
    w = gaussian_weight(times, t0)
    assert ((w >= 0.0) & (w <= 1.0)).all()
    assert (np.diff(w) <= 0.0).all()
    assert (w[times < t0] > 0.0).all()
    assert (w[times > t0] == 0.0).all()


def test_gaussian_speed_equivalence_holds_in_general(times: npt.NDArray[np.float64]) -> None:
    for v in (0.5, 0.8, 1.25):
        np.testing.assert_allclose(gaussian_weight(times / v, 45.0), gaussian_weight(times, v * 45))


@pytest.mark.parametrize("weight", [gaussian_weight, cutoff_weight])
def test_unreachable_pairs_get_zero(weight: Weight) -> None:
    np.testing.assert_array_equal(weight([np.inf, 10.0], 45.0)[:1], [0.0])


def test_broadcasts_one_t0_per_mode() -> None:
    # Two pairs (rows) by two modes (columns): walking T₀ = 45, car T₀ = 20.
    t = np.array([[30.0, 30.0], [10.0, 10.0]])
    w = gaussian_weight(t, np.array([45.0, 20.0]))
    assert w.shape == (2, 2)
    assert w[0, 0] == pytest.approx(0.49358, abs=5e-6)
    assert w[0, 1] == 0.0
    assert w[1, 1] == pytest.approx(gaussian_weight(10.0, 20.0))


def test_cutoff_is_zero_or_one(times: npt.NDArray[np.float64]) -> None:
    w = cutoff_weight(times, 45.0)
    np.testing.assert_array_equal(w, (times <= 45.0).astype(float))


@pytest.mark.parametrize("weight", [gaussian_weight, cutoff_weight])
@pytest.mark.parametrize(
    ("t", "t0", "message"),
    [
        (np.nan, 45.0, "NaN"),
        (-1.0, 45.0, "negative"),
        (10.0, 0.0, "T₀"),
        (10.0, -5.0, "T₀"),
        (10.0, np.inf, "T₀"),
        (10.0, np.nan, "T₀"),
    ],
)
def test_invalid_inputs_are_refused(weight: Weight, t: float, t0: float, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        weight(t, t0)
