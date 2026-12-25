"""Access weight ``w(T)``: Gaussian decay with cut-off, and the plain cut-off (Spec 01 §4.3).

Decided in OQ-3 (Spec 01 R9, R10). Both functions work element-wise on NumPy arrays and
broadcast travel times against ``T₀``, so one call covers every unit, facility, group and mode.
Resolving ``T₀`` per mode, group and service is not done here (OQ-3 levels; Spec 01 R9).
:data:`WEIGHT_FORMS` names the two forms, as a run records them (``w_form``).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

import numpy as np
import numpy.typing as npt

__all__ = [
    "BASELINE_WEIGHT_FORM",
    "WEIGHT_FORMS",
    "WeightFunction",
    "cutoff_weight",
    "gaussian_weight",
]

WeightFunction = Callable[[npt.ArrayLike, npt.ArrayLike], npt.NDArray[np.float64]]
"""``(travel times, T₀) -> weights``: a form of ``w(T)``."""

_EXP_HALF = math.exp(-0.5)


def _validated(
    travel_time_min: npt.ArrayLike, t0_min: npt.ArrayLike
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Return both inputs as float arrays, broadcast together, after checking their values."""
    t = np.asarray(travel_time_min, dtype=np.float64)
    t0 = np.asarray(t0_min, dtype=np.float64)
    if np.isnan(t).any():
        raise ValueError("travel times contain NaN; use inf for unreachable pairs")
    if (t < 0).any():
        raise ValueError("travel times must not be negative")
    if not (np.isfinite(t0) & (t0 > 0)).all():
        raise ValueError("T₀ must be finite and greater than 0 minutes")
    t, t0 = np.broadcast_arrays(t, t0)
    return t, t0


def gaussian_weight(
    travel_time_min: npt.ArrayLike, t0_min: npt.ArrayLike
) -> npt.NDArray[np.float64]:
    """Gaussian access weight with cut-off ``T₀`` (Spec 01 §4.3, R9; OQ-3).

    ``w(T) = [exp(-½ (T/T₀)²) - exp(-½)] / [1 - exp(-½)]`` for ``T ≤ T₀``, and 0 for ``T > T₀``.
    So ``w(0) = 1``, ``w(T₀) = 0``, the weight decreases with ``T`` and is one half at about
    ``0.66 · T₀``. Because ``w`` depends on ``T/T₀`` only, a speed factor ``v`` is the same as
    scaling ``T₀``: ``w(T/v; T₀) = w(T; v·T₀)`` (OQ-36).

    Args:
        travel_time_min: Travel times ``T`` in minutes, any shape; ``inf`` for unreachable
            pairs (weight 0). Must not be negative or NaN.
        t0_min: Cut-off ``T₀`` in minutes, finite and greater than 0, broadcastable against
            ``travel_time_min`` (a scalar, or for example one value per mode).

    Returns:
        Dimensionless weights in ``[0, 1]``, with the broadcast shape of both inputs.

    Raises:
        ValueError: If a travel time is negative or NaN, or a ``T₀`` is not finite and positive.
    """
    t, t0 = _validated(travel_time_min, t0_min)
    inside = t <= t0
    ratio = np.divide(t, t0, out=np.zeros_like(t), where=inside)
    decay = (np.exp(-0.5 * ratio**2) - _EXP_HALF) / (1.0 - _EXP_HALF)
    return np.where(inside, np.clip(decay, 0.0, 1.0), 0.0)


def cutoff_weight(travel_time_min: npt.ArrayLike, t0_min: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Plain cut-off access weight, for sensitivity analysis only (Spec 01 §4.3, R10; OQ-3).

    ``w(T) = 1`` for ``T ≤ T₀``, and 0 for ``T > T₀``. Never the baseline form: a run that uses
    it records so (Spec 01 R10).

    Args:
        travel_time_min: Travel times ``T`` in minutes, any shape; ``inf`` for unreachable
            pairs (weight 0). Must not be negative or NaN.
        t0_min: Cut-off ``T₀`` in minutes, finite and greater than 0, broadcastable against
            ``travel_time_min``.

    Returns:
        Dimensionless weights, 0 or 1, with the broadcast shape of both inputs.

    Raises:
        ValueError: If a travel time is negative or NaN, or a ``T₀`` is not finite and positive.
    """
    t, t0 = _validated(travel_time_min, t0_min)
    return np.where(t <= t0, 1.0, 0.0)


BASELINE_WEIGHT_FORM: Final = "gaussian"
"""The form of every baseline result (Spec 01 R9; OQ-3)."""
WEIGHT_FORMS: Mapping[str, WeightFunction] = MappingProxyType(
    {BASELINE_WEIGHT_FORM: gaussian_weight, "cutoff": cutoff_weight}
)
"""Weight forms by the name a run records: ``gaussian`` (R9) and ``cutoff``, the alternative for
sensitivity analysis only (R10; OQ-3, OQ-43)."""
