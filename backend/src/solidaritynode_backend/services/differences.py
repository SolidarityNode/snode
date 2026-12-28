"""How two chosen runs differ: draw by draw, or by their medians (ADR 0017, "Differences"; #43).

Two runs with the same data version, parameter set, model version, seed and configuration share
their draws, so only their scenarios differ and the difference is taken in each draw:

* against the current situation it is the difference **stored** with the scenario run;
* between two scenarios it is computed from the samples files, while both exist.

Otherwise the difference is that of the two medians, without an interval, and
:attr:`RunDifferences.not_paired` says why.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt
import pyarrow as pa
from solidaritynode_core.uncertainty import DifferenceSummary, summarise_differences
from sqlalchemy.orm import Session

from solidaritynode_backend.orm import Run
from solidaritynode_backend.schemas.api import NotPaired, ResultRow, RunDifference
from solidaritynode_backend.services.retention import samples_state
from solidaritynode_backend.services.runs import (
    BASELINE_MODEL_ID,
    gives_own_effect,
    result_interval,
    same_content,
    weight_form,
)
from solidaritynode_backend.services.samples import SamplesIntegrityError, read_samples

__all__ = ["CellKey", "RunDifferences", "cell_key", "other_differences", "run_differences"]

type CellKey = tuple[str, str, str, str]
"""Spatial unit, group, service and indicator."""

_KEY_COLUMNS = ("unit_id", "group_id", "service_id", "indicator")


@dataclass(frozen=True, slots=True)
class RunDifferences:
    """The draw-by-draw differences A − B, or why there are none.

    Attributes:
        not_paired: Why the draws of the two runs cannot be paired; empty when they are.
        by_cell: Per cell, the summary of the draw-by-draw differences; ``None`` where a run has
            no value. Empty when ``not_paired`` is not.
    """

    not_paired: list[NotPaired]
    by_cell: Mapping[CellKey, DifferenceSummary | None] = field(default_factory=dict)


def cell_key(row: ResultRow) -> CellKey:
    """The cell of a result row."""
    return row.unit_id, row.group_id, row.service_id, row.indicator


def other_differences(a: Run, b: Run) -> list[RunDifference]:
    """What differs between two runs besides scenario, data version and weight form (R10).

    The parameter set is compared by the SHA-256 of what is drawn, so a change of a source only
    is no difference (ADR 0021).
    """
    config_a, config_b = a.config or {}, b.config or {}
    differs: dict[RunDifference, bool] = {
        "parameter_set": a.parameter_set_sha256 != b.parameter_set_sha256,
        "seed": a.seed != b.seed,
        "n_samples": config_a.get("n_samples") != config_b.get("n_samples"),
        "model_version": a.model_version != b.model_version,
        "interval_quantiles": config_a.get("interval_quantiles")
        != config_b.get("interval_quantiles"),
    }
    return [name for name, different in differs.items() if different]


def run_differences(
    db: Session, a: Run, b: Run, rows_a: list[ResultRow], rows_b: list[ResultRow]
) -> RunDifferences:
    """The differences A − B of two finished runs of the same model (ADR 0017; #43).

    Args:
        db: Database session.
        a: Run A.
        b: Run B.
        rows_a: The stored results of A.
        rows_b: The stored results of B.
    """
    settings: list[NotPaired] = []
    if a.data_version_id != b.data_version_id:
        settings.append("data_version")
    if weight_form(a) != weight_form(b):
        settings.append("weight_form")
    settings.extend(other_differences(a, b))
    if settings:
        return RunDifferences(settings)
    low, high = result_interval(a.config or {})
    if a.scenario_id == b.scenario_id and same_content(db, a, b):
        # The same calculation, so every draw is the same.
        nothing = DifferenceSummary(0.0, 0.0, 0.0, (low, high), 0.0, 0)
        return RunDifferences(
            [], {cell_key(r): nothing if r.median is not None else None for r in rows_a}
        )
    if b.is_baseline and gives_own_effect(a.diagnostics):
        return RunDifferences([], {cell_key(r): _stored(r, (low, high)) for r in rows_a})
    # The interval of −x is that of x turned around only when the levels are symmetrical.
    if a.is_baseline and gives_own_effect(b.diagnostics) and abs(low + high - 1) < 1e-9:
        return RunDifferences([], {cell_key(r): _opposite(_stored(r, (low, high))) for r in rows_b})
    scenario = b if a.is_baseline else a
    if (
        a.is_baseline != b.is_baseline
        and scenario.model_id == BASELINE_MODEL_ID
        and not gives_own_effect(scenario.diagnostics)
    ):
        return RunDifferences(["earlier_run"])
    if any(samples_state(db, run) != "available" for run in (a, b)):
        return RunDifferences(["samples_deleted"])
    try:
        return RunDifferences([], _from_samples(a, b, (low, high)))
    except SamplesIntegrityError:
        return RunDifferences(["samples_damaged"])


def _stored(row: ResultRow, levels: tuple[float, float]) -> DifferenceSummary | None:
    """The difference stored with a scenario run, ``None`` where it has none."""
    if (
        row.difference is None
        or row.difference_low is None
        or row.difference_high is None
        or row.changed_share is None
    ):
        return None
    return DifferenceSummary(
        row.difference, row.difference_low, row.difference_high, levels, row.changed_share, 0
    )


def _opposite(d: DifferenceSummary | None) -> DifferenceSummary | None:
    if d is None:
        return None
    # 0.0 − x and not −x, so that 0 does not become −0.
    return DifferenceSummary(
        0.0 - d.median, 0.0 - d.high, 0.0 - d.low, d.interval, d.changed_share, d.n_samples
    )


def _from_samples(
    a: Run, b: Run, levels: tuple[float, float]
) -> dict[CellKey, DifferenceSummary | None]:
    """The differences of two scenario runs from their samples files (ADR 0008)."""
    indicators = {str(i["id"]) for i in a.indicators or []}
    keys_a, draws_a = _draws(a)
    keys_b, draws_b = _draws(b)
    at_b = {key: i for i, key in enumerate(keys_b)}
    pairs = [
        (key, i, at_b[key]) for i, key in enumerate(keys_a) if key[3] in indicators and key in at_b
    ]
    if draws_a.shape[1] != draws_b.shape[1]:
        raise SamplesIntegrityError("the samples files have different numbers of draws")
    found = summarise_differences(
        draws_a[[i for _, i, _ in pairs]], draws_b[[j for _, _, j in pairs]], levels
    )
    return {key: d for (key, _, _), d in zip(pairs, found, strict=True)}


def _draws(run: Run) -> tuple[list[CellKey], npt.NDArray[np.float64]]:
    """The cells of a samples file and their draws, one row per cell.

    The file holds the draws of each cell together, in the order of the joint draws (ADR 0008).
    """
    table: pa.Table = read_samples(str(run.samples_path), run.samples_sha256, str(run.id))
    n = int((run.config or {})["n_samples"])
    sample = table.column("sample").to_numpy()
    if len(sample) % n or np.any(sample.reshape(-1, n) != np.arange(n)):
        raise SamplesIntegrityError("the samples file does not hold every draw of every cell")
    first = np.arange(0, len(sample), n)
    columns = [table.column(c).take(first).to_pylist() for c in _KEY_COLUMNS]
    keys: list[CellKey] = list(zip(*columns, strict=True))
    values = table.column("value").to_numpy().astype(np.float64).reshape(-1, n)
    return keys, values
