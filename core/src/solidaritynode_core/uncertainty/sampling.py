"""Joint Monte Carlo draws from the parameter set, and the runner (Spec 01 R23, R24; OQ-4).

**One row, one random variable** (ADR 0021). The sampler draws every row of
``parameters/values.csv`` ``n`` times. Wherever a row applies, draw ``n`` uses the same value:
units, groups and services that share a row share its draw (joint draws, R23).

**One random stream per row.** A row's draws come from a generator seeded with the run's seed
and the row's key, so adding, removing or overriding one row never changes the draws of the
others. Two runs that differ in one local override then differ only through that override
(ADR 0021 overrides; sensitivity, R27).

**Which row applies** (ADR 0021): among the rows whose filled key columns all match a cell, the
most specific one, comparing ``facility_id``, then ``area_id`` (a spatial unit before its
municipality), then ``service_id``, then ``group_id``. ``ALL`` is the all-residents lens, never
a fallback for a group: a group without a row of its own for a parameter it needs **is not
computed** and is reported (maintainer, 2026-12-10).

Families and their exact parameters (ADR 0021): ``fixed`` (``value``), ``triangular`` and
``pert`` (``low``, ``most_likely``, ``high``; PERT with shape 4), ``beta`` (``alpha``,
``beta``), ``lognormal`` (``median``, ``gsd``).

**Expert ranges are widened at the draw** (OQ-45 point 4, amended 2026-12-16; ADR 0021). A
three-point row whose ``source_level`` is ``expert`` stores what the expert said; when drawn,
its low and high move away from the most likely by the factor of the row ``expert_widening``
(1 when the set has none), clipped to the physical range (≥ 0; ≤ 1 for shares).

**Group and all residents drawn together** (OQ-45 point 6). The ``demand_rate`` and
``intensity`` rows of every group and of ``ALL`` for the same service (and area) share one
uniform number per draw, turned into each row's value by its inverse distribution function.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt
from scipy import optimize, stats

from solidaritynode_core.model import IndexedValues
from solidaritynode_core.model.notation import Dim

__all__ = [
    "COMMON_QUANTILE_PARAMETERS",
    "EXPERT_WIDENING",
    "FAMILIES",
    "KEY_COLUMNS",
    "SHARE_PARAMETERS",
    "MissingParameterError",
    "MonteCarloResult",
    "ParameterDraws",
    "ParameterRow",
    "ParameterSampler",
    "ParameterSetSampler",
    "draw_row",
    "expert_sigma",
    "quantile_row",
    "run_monte_carlo",
    "widen_expert_row",
]

KEY_COLUMNS = (
    "group_id",
    "service_id",
    "mode",
    "component",
    "area_id",
    "facility_id",
    "zone_type",
)
"""Key columns of a parameter row (ADR 0021); ``zone_type`` keys traffic and parking (OQ-53)."""
"""Key columns of ``parameters/values.csv`` (ADR 0021)."""

FAMILIES: dict[str, tuple[str, ...]] = {
    "fixed": ("value",),
    "triangular": ("low", "most_likely", "high"),
    "pert": ("low", "most_likely", "high"),
    "beta": ("alpha", "beta"),
    "lognormal": ("median", "gsd"),
}
"""Distribution families and their columns (ADR 0021)."""

SHARE_PARAMETERS = frozenset({"demand_rate", "car_access_share", "availability"})
"""Parameters that are shares in [0, 1]: a widened expert range is clipped at 1 (OQ-45)."""
COMMON_QUANTILE_PARAMETERS = frozenset({"demand_rate", "intensity"})
"""Parameters whose group and ``ALL`` rows share a quantile per draw (OQ-45 point 6)."""
EXPERT_WIDENING = "expert_widening"
"""Parameter of the factor that widens expert ranges, default 2.4 (OQ-45 point 4)."""


class ParameterSampler(Protocol):
    """Draws of uncertain parameters for a run (Spec 01 R23, R24)."""

    def sample(self, n_samples: int, seed: int) -> ParameterDraws:
        """Return ``n_samples`` draws of every parameter row; the same seed, the same draws."""
        ...


class MissingParameterError(LookupError):
    """No row of a parameter matches a cell (ADR 0021): the cell is not computed and reported."""


@dataclass(frozen=True)
class ParameterRow:
    """One row of ``parameters/values.csv``: one uncertain quantity (ADR 0021).

    Args:
        parameter: Parameter code (``demand_rate``, ``t0``, …).
        key: Filled key columns only, column name to value.
        family: A key of :data:`FAMILIES`.
        numbers: The family's columns, as numbers.
        expert: The row is an expert's three-point range (``source_level`` ``expert`` and
            family ``pert`` or ``triangular``): widened at the draw (OQ-45 point 4).

    Raises:
        ValueError: On an unknown family or key column, or missing or wrong numbers.
    """

    parameter: str
    key: Mapping[str, str]
    family: str
    numbers: Mapping[str, float]
    expert: bool = False

    def __post_init__(self) -> None:
        """Check the family, its numbers and the key columns."""
        if self.family not in FAMILIES:
            raise ValueError(f"{self.label}: unknown family {self.family!r}")
        if unknown := set(self.key) - set(KEY_COLUMNS):
            raise ValueError(f"{self.label}: unknown key columns {sorted(unknown)}")
        if missing := [c for c in FAMILIES[self.family] if c not in self.numbers]:
            raise ValueError(f"{self.label}: family {self.family} needs {missing}")
        n = self.numbers
        if self.family in ("pert", "triangular") and not (
            n["low"] <= n["most_likely"] <= n["high"] and n["low"] < n["high"]
        ):
            raise ValueError(f"{self.label}: needs low <= most_likely <= high and low < high")
        if self.family == "beta" and not (n["alpha"] > 0 and n["beta"] > 0):
            raise ValueError(f"{self.label}: alpha and beta must be > 0")
        if self.family == "lognormal" and not (n["median"] > 0 and n["gsd"] > 1):
            raise ValueError(f"{self.label}: needs median > 0 and gsd > 1")

    @property
    def label(self) -> str:
        """Stable text name of the row, for example ``t0|group_id=G-OLD|mode=walk``."""
        return "|".join(
            [self.parameter, *(f"{c}={self.key[c]}" for c in KEY_COLUMNS if c in self.key)]
        )

    @classmethod
    def from_csv(cls, row: Mapping[str, str]) -> ParameterRow:
        """Build a row from the text columns of ``parameters/values.csv``."""
        family = row["family"].strip()
        return cls(
            parameter=row["parameter"].strip(),
            key={c: row[c].strip() for c in KEY_COLUMNS if row.get(c, "").strip()},
            family=family,
            numbers={c: float(row[c]) for c in FAMILIES.get(family, ()) if row.get(c, "").strip()},
            expert=(row.get("source_level") or "").strip() == "expert"
            and family in ("pert", "triangular"),
        )


def draw_row(row: ParameterRow, n: int, rng: np.random.Generator) -> npt.NDArray[np.float64]:
    """Draw ``n`` values of one row with ``rng`` (ADR 0021 families; OQ-4).

    PERT uses shape 4: ``low + (high − low) · Beta(α, β)`` with
    ``α = 1 + 4 (most_likely − low) / (high − low)`` and ``β = 1 + 4 (high − most_likely) /
    (high − low)``. Lognormal uses ``μ = ln median`` and ``σ = ln gsd``.

    Args:
        row: The row.
        n: Number of draws, at least 1.
        rng: The generator; the only source of randomness.

    Returns:
        ``n`` draws in the unit of the parameter.

    Spec: ADR 0021 (families); Spec 01 R24.
    """
    if n < 1:
        raise ValueError("the number of draws must be at least 1")
    p = row.numbers
    if row.family == "fixed":
        return np.full(n, p["value"], dtype=np.float64)
    if row.family == "triangular":
        return rng.triangular(p["low"], p["most_likely"], p["high"], size=n)
    if row.family == "pert":
        width = p["high"] - p["low"]
        a = 1 + 4 * (p["most_likely"] - p["low"]) / width
        b = 1 + 4 * (p["high"] - p["most_likely"]) / width
        return p["low"] + width * rng.beta(a, b, size=n)
    if row.family == "beta":
        return rng.beta(p["alpha"], p["beta"], size=n)
    return rng.lognormal(np.log(p["median"]), np.log(p["gsd"]), size=n)


def widen_expert_row(row: ParameterRow, factor: float) -> ParameterRow:
    """Widen an expert's range by ``factor`` around its most likely value (OQ-45 point 4).

    ``low' = most_likely − factor · (most_likely − low)`` and ``high' = most_likely + factor ·
    (high − most_likely)``, clipped to ≥ 0 and, for shares, ≤ 1. Other rows come back as they
    are. Example: 0.7 / 0.8 / 0.9 with factor 2.4 becomes 0.56 / 0.8 / 1.04.

    Spec: Spec 01 R34; OQ-45 point 4 (amended 2026-12-16); ADR 0021.
    """
    if not row.expert or factor == 1.0:
        return row
    n = row.numbers
    ml = n["most_likely"]
    low = max(ml - factor * (ml - n["low"]), 0.0)
    high = ml + factor * (n["high"] - ml)
    if row.parameter in SHARE_PARAMETERS:
        high = min(high, 1.0)
    return ParameterRow(
        row.parameter,
        row.key,
        row.family,
        {**n, "low": low, "high": high},
        expert=True,
    )


def quantile_row(row: ParameterRow, u: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Values of one row at uniform numbers ``u`` in (0, 1): its inverse distribution function.

    Used where rows share a quantile per draw (OQ-45 point 6): the same ``u`` gives every row
    the same position in its own distribution.

    Spec: OQ-45 point 6; ADR 0021 (families).
    """
    q = np.asarray(u, dtype=np.float64)
    p = row.numbers
    if row.family == "fixed":
        return np.full(q.shape, p["value"], dtype=np.float64)
    if row.family == "triangular":
        width = p["high"] - p["low"]
        dist = stats.triang((p["most_likely"] - p["low"]) / width, loc=p["low"], scale=width)
        return np.asarray(dist.ppf(q), dtype=np.float64)
    if row.family == "pert":
        width = p["high"] - p["low"]
        a = 1 + 4 * (p["most_likely"] - p["low"]) / width
        b = 1 + 4 * (p["high"] - p["most_likely"]) / width
        return np.asarray(p["low"] + width * stats.beta.ppf(q, a, b), dtype=np.float64)
    if row.family == "beta":
        return np.asarray(stats.beta.ppf(q, p["alpha"], p["beta"]), dtype=np.float64)
    return np.asarray(
        np.exp(np.log(p["median"]) + np.log(p["gsd"]) * stats.norm.ppf(q)), dtype=np.float64
    )


def expert_sigma(width: float, coverage: float = 0.9) -> float:
    """σ of a lognormal factor with median 1 that has ``coverage`` of its draws within ±width.

    Solves ``Φ(ln(1 + width) / σ) − Φ(ln(1 − width) / σ) = coverage`` (OQ-45: a value given by an
    expert is drawn as value × factor, 90 % within the expert width, ±50 % provisionally).

    Raises:
        ValueError: If ``width`` is not in (0, 1) or ``coverage`` not in (0, 1).

    Spec: Spec 01 R34; OQ-45 (amended 2026-12-16).
    """
    if not (0 < width < 1 and 0 < coverage < 1):
        raise ValueError("width and coverage must lie in (0, 1)")
    up, down = np.log1p(width), np.log1p(-width)

    def inside(sigma: float) -> float:
        return float(stats.norm.cdf(up / sigma) - stats.norm.cdf(down / sigma)) - coverage

    return float(optimize.brentq(inside, 1e-6, 50.0))


def _row_rng(seed: int, label: str) -> np.random.Generator:
    """A generator for one row: the run's seed and a hash of the row's label (ADR 0008)."""
    digest = hashlib.sha256(label.encode("utf-8")).digest()
    words = [int.from_bytes(digest[i : i + 4], "little") for i in range(0, 16, 4)]
    return np.random.default_rng(np.random.SeedSequence(entropy=seed, spawn_key=tuple(words)))


@dataclass(frozen=True)
class ParameterDraws:
    """Draws of every row of a parameter set, with the rule for which row applies (ADR 0021).

    Attributes:
        rows: The rows, in the order of the parameter set.
        draws: Draws per row label, each of length :attr:`n`.
        n: Number of draws.
        seed: The run's seed.
        widening: The factor applied to expert ranges (OQ-45 point 4).
        widening_default: ``True`` when the set has no ``expert_widening`` row (factor 1).
    """

    rows: tuple[ParameterRow, ...]
    draws: Mapping[str, npt.NDArray[np.float64]]
    n: int
    seed: int
    widening: float = 1.0
    widening_default: bool = False

    def generator(self, label: str) -> np.random.Generator:
        """Return a random stream for ``label`` from the run's seed (ADR 0008).

        The same label gives the same numbers; used for draws that are not rows of the set,
        such as expert facility inputs (OQ-45).
        """
        return _row_rng(self.seed, label)

    def find(
        self,
        parameter: str,
        *,
        group: str | None = None,
        service: str | None = None,
        mode: str | None = None,
        component: str | None = None,
        unit: str | None = None,
        municipality: str | None = None,
        facility: str | None = None,
        zone: str | None = None,
    ) -> ParameterRow | None:
        """Return the most specific row of ``parameter`` that matches a cell, or ``None``.

        A row matches when each of its filled key columns equals the cell's value (``area_id``
        equals the cell's unit or its municipality). Specificity compares ``facility_id``, then
        ``area_id`` (unit 2, municipality 1, none 0), then ``service_id``, then ``group_id``,
        then ``zone_type`` (a row for the cell's zone type before the row for the whole area;
        OQ-53). ``ALL`` matches only the all-residents cell.

        Spec: ADR 0021 "Which row applies"; Spec 01 R9, R24.
        """
        cell = {
            "group_id": group,
            "service_id": service,
            "mode": mode,
            "component": component,
            "facility_id": facility,
            "zone_type": zone,
        }
        best: tuple[int, int, int, int, int] | None = None
        chosen: ParameterRow | None = None
        for row in self.rows:
            if row.parameter != parameter:
                continue
            if any(row.key[c] != cell[c] for c in cell if c in row.key):
                continue
            area = row.key.get("area_id")
            if area is None:
                area_rank = 0
            elif area == unit:
                area_rank = 2
            elif area == municipality:
                area_rank = 1
            else:
                continue
            rank = (
                int("facility_id" in row.key),
                area_rank,
                int("service_id" in row.key),
                int("group_id" in row.key),
                int("zone_type" in row.key),
            )
            if best is None or rank > best:
                best, chosen = rank, row
        return chosen

    def resolve(self, parameter: str, **cell: str | None) -> npt.NDArray[np.float64]:
        """Return the draws of the row that applies to a cell (see :meth:`find`).

        Raises:
            MissingParameterError: If no row matches; the message names the parameter and the
                cell. The caller does not compute that cell and reports it.
        """
        row = self.find(parameter, **cell)
        if row is None:
            named = ", ".join(f"{k} {v}" for k, v in cell.items() if v is not None)
            raise MissingParameterError(f"{parameter}: no row for {named}")
        return self.draws[row.label]

    def as_table(self) -> IndexedValues:
        """Every row's draws for storage next to the samples (R26, #75).

        Returns:
            Values with dims ``(state, sample)``: the ``state`` labels are the row labels
            (:attr:`ParameterRow.label`).
        """
        labels = [r.label for r in self.rows]
        return IndexedValues(
            np.stack([self.draws[label] for label in labels]),
            {Dim.STATE: labels, Dim.SAMPLE: list(range(self.n))},
            name="parameter_draws",
        )


@dataclass(frozen=True)
class ParameterSetSampler:
    """Draw every row of a parameter set, one stream per row (Spec 01 R23, R24; OQ-4).

    Implements :class:`~solidaritynode_core.uncertainty.ParameterSampler`.

    Raises:
        ValueError: If two rows have the same key.
    """

    rows: tuple[ParameterRow, ...]

    def __post_init__(self) -> None:
        """Refuse duplicate keys (ADR 0021)."""
        labels = [r.label for r in self.rows]
        if len(set(labels)) != len(labels):
            raise ValueError("two rows of the parameter set have the same key")

    @classmethod
    def from_csv(cls, rows: Iterable[Mapping[str, str]]) -> ParameterSetSampler:
        """Build a sampler from the text rows of ``parameters/values.csv``."""
        return cls(tuple(ParameterRow.from_csv(r) for r in rows))

    def sample(self, n_samples: int, seed: int) -> ParameterDraws:
        """Draw every row ``n_samples`` times; the same seed gives the same draws.

        Expert ranges are widened first; group and ``ALL`` rows of ``demand_rate`` and
        ``intensity`` for the same service share a uniform number per draw (OQ-45).

        Raises:
            ValueError: If ``expert_widening`` is not a ``fixed`` row.

        Spec: Spec 01 R23, R24, R34; OQ-45; ADR 0008, ADR 0021.
        """
        factor_row = next(
            (r for r in self.rows if r.parameter == EXPERT_WIDENING and not r.key), None
        )
        if factor_row is not None and factor_row.family != "fixed":
            raise ValueError(f"{factor_row.label}: the widening factor must be fixed")
        widening = factor_row.numbers["value"] if factor_row is not None else 1.0
        rows = [widen_expert_row(r, widening) for r in self.rows]
        groups: dict[str, list[ParameterRow]] = {}
        for r in rows:
            if r.parameter in COMMON_QUANTILE_PARAMETERS and "group_id" in r.key:
                key = "|".join(
                    ["common", r.parameter]
                    + [f"{c}={r.key[c]}" for c in KEY_COLUMNS if c in r.key and c != "group_id"]
                )
                groups.setdefault(key, []).append(r)
        draws: dict[str, npt.NDArray[np.float64]] = {}
        for key, members in groups.items():
            u = _row_rng(seed, key).random(n_samples)
            for r in members:
                draws[r.label] = quantile_row(r, u)
        for r in rows:
            if r.label not in draws:
                draws[r.label] = draw_row(r, n_samples, _row_rng(seed, r.label))
        return ParameterDraws(tuple(rows), draws, n_samples, seed, widening, factor_row is None)


ROW_SUMMARY_DRAWS = 20_000
"""Draws used to describe one row in words (median and 90 % interval, #120)."""


def describe_row(
    row: Mapping[str, str],
    interval: tuple[float, float] = (0.05, 0.95),
    widening: float = 1.0,
) -> tuple[float, float, float]:
    """Median and interval of one parameter row, for showing it to people (ADR 0021; #120).

    PERT, triangular and Beta have no closed-form quantiles in the standard library, so the row
    is drawn :data:`ROW_SUMMARY_DRAWS` times with a fixed seed: the same row always gets the
    same description. A ``fixed`` row is its value three times.

    Args:
        row: Text columns of one ``parameters/values.csv`` row (key columns may be empty).
        interval: Lower and upper quantile, the 90 % interval by default (R30).
        widening: The set's ``expert_widening`` factor: an expert's range is described as it
            is drawn, widened (OQ-45 point 4).

    Returns:
        ``(median, low, high)`` in the parameter's unit.

    Raises:
        ValueError: If the row's family or columns are invalid.

    Spec: Spec 01 R24, R30; ADR 0021 "Families".
    """
    parsed = widen_expert_row(ParameterRow.from_csv(row), widening)
    values = draw_row(parsed, ROW_SUMMARY_DRAWS, np.random.default_rng(0))
    low, median, high = np.quantile(values, (interval[0], 0.5, interval[1]))
    return float(median), float(low), float(high)


@dataclass(frozen=True)
class MonteCarloResult:
    """Outputs of a Monte Carlo run and the inputs they came from (Spec 01 R23, R26).

    Attributes:
        outputs: Model outputs by name, each with a ``sample`` dimension of size ``n``.
        inputs: The draws of every parameter row, for storage next to the samples.
        seed: The run's seed.
        n: Number of draws.
    """

    outputs: Mapping[str, IndexedValues]
    inputs: ParameterDraws
    seed: int
    n: int


def run_monte_carlo(
    model: Callable[[ParameterDraws], Mapping[str, IndexedValues]],
    sampler: ParameterSampler,
    n_samples: int,
    seed: int,
) -> MonteCarloResult:
    """Run a model once on all draws (vectorised over ``sample``) (Spec 01 R23; OQ-4).

    The model receives the draws of every row and computes all draws at once: the core
    functions carry a ``sample`` dimension through. Randomness comes only from ``seed``.

    Args:
        model: Function from the draws to named outputs.
        sampler: Any :class:`ParameterSampler`, normally :class:`ParameterSetSampler`.
        n_samples: Number of draws, at least 1.
        seed: The run's seed (recorded on the run, ADR 0008).

    Returns:
        The outputs and the input draws.

    Raises:
        ValueError: If an output lacks the ``sample`` dimension of size ``n_samples``.

    Spec: Spec 01 R23, R24, R26; KA-7.
    """
    inputs = sampler.sample(n_samples, seed)
    outputs = dict(model(inputs))
    for name, values in outputs.items():
        if not values.has(Dim.SAMPLE) or len(values.labels(Dim.SAMPLE)) != n_samples:
            raise ValueError(f"output {name!r} needs a sample dimension of size {n_samples}")
    return MonteCarloResult(outputs, inputs, seed, n_samples)
