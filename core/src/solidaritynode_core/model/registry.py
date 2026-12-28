"""Model registry: models a run can execute, with id, version and a pure run function.

Spec 00 §3 (Run): a run records the **model and parameter version**. A registered model is a
pure function ``(study area, scenario, config, seed) -> ModelResult``; randomness comes only from
the ``seed`` (AGENTS.md). Bump the version whenever outputs can change.

Registered models (Spec 01 §8.2):

* ``diagnostic-v0`` (:mod:`solidaritynode_core.validation.diagnostic`) proves the pipeline and
  is **not a research result**.
* ``paper1-service-gap`` (:mod:`solidaritynode_core.service_gap.paper1`): the Paper 1 service
  gap (Spec 01, first slice). It reads the parameter set (ADR 0021).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal

import numpy as np
import numpy.typing as npt

from solidaritynode_core.model.ids import GroupId, ServiceId, UnitId
from solidaritynode_core.model.study_area import StudyArea

__all__ = [
    "STATIC_TIME",
    "CellSamples",
    "IndicatorSpec",
    "InputDraws",
    "ModelFn",
    "ModelRegistry",
    "ModelResult",
    "ModelSpec",
    "ProgressFn",
    "ResultCell",
    "get_registry",
]

STATIC_TIME = "static"
"""Time label of results that do not vary in time (unit of analysis keeps the time dimension)."""


@dataclass(frozen=True, slots=True)
class IndicatorSpec:
    """Description of one output indicator.

    Attributes:
        id: Indicator id (for example ``diagnostic_noise``).
        label: Human-readable label.
        unit: Unit of measure (for example ``min`` or ``count``). Use ``probability`` for
            outputs that are probabilities in [0, 1]: the frontend then shows them on a fixed
            0–1 scale labelled as a probability (ADR 0007).
        deterministic: ``True`` when the value carries no uncertainty (interval equals value).
        group_dependent: ``False`` when the value is the same for every group (it is still
            reported per group to keep the unit of analysis, AGENTS.md invariant 1).
        better: Which direction is better for the people concerned: ``"lower"`` (for example
            a travel time), ``"higher"``, or ``None`` when neither (a count, a diagnostic
            value). Screens use it to say whether a change is better or worse; it never enters
            a computation.
        additive: ``True`` when values of different spatial units may be added (a quantity of
            one service per reference period, such as demand or supply in service units per
            week). Municipality totals are computed draw by draw for these indicators only
            (Spec 01 §4.5; ADR 0017); shares, coverages and times are never added.
    """

    id: str
    label: str
    unit: str
    deterministic: bool
    group_dependent: bool
    better: Literal["lower", "higher"] | None = None
    additive: bool = False


@dataclass(frozen=True, slots=True)
class ResultCell:
    """Summary value of one indicator for ``unit × group × service × time``.

    Attributes:
        unit: Spatial unit (core units only).
        group: Population group.
        service: Service.
        time: Time label (:data:`STATIC_TIME` for static results).
        indicator: Indicator id.
        value: Central value (mean of samples, or the deterministic value); ``None`` when not
            computable (for example no reachable facility).
        low: Lower bound of the interval (5th percentile for sampled indicators).
        high: Upper bound of the interval (95th percentile for sampled indicators).
        baseline: Value without the scenario, when the model computes it in the same run.
    """

    unit: UnitId
    group: GroupId
    service: ServiceId
    time: str
    indicator: str
    value: float | None
    low: float | None
    high: float | None
    baseline: float | None = None


@dataclass(frozen=True, slots=True, eq=False)
class CellSamples:
    """Monte Carlo samples of one indicator for one cell (stored by the caller, ADR 0008).

    ``values[i]`` belongs to the run's **joint** draw ``i``: across all cells of a run, the same
    index ``i`` uses the same values of every shared uncertain parameter (across units, groups and
    services). Models must sample jointly, never independently per cell, so that totals computed
    sample by sample (:func:`solidaritynode_core.uncertainty.summarise_total`) get correct
    intervals.

    Attributes:
        unit: Spatial unit.
        group: Population group.
        service: Service.
        time: Time label.
        indicator: Indicator id.
        values: One-dimensional array of draws.
    """

    unit: UnitId
    group: GroupId
    service: ServiceId
    time: str
    indicator: str
    values: npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True, eq=False)
class InputDraws:
    """The draws of one uncertain input of a run, for storage next to the samples (R26; #75).

    ``values[i]`` is the value the run used in joint draw ``i`` (the same index as
    :class:`CellSamples`), so every result can be traced back to the inputs that produced it.

    Attributes:
        parameter: Parameter code (``demand_rate``, ``t0``, …; ADR 0021).
        key: The filled key columns of its row (``group_id``, ``service_id``, ``mode``,
            ``component``, ``area_id``, ``facility_id``).
        values: One-dimensional array of draws.
    """

    parameter: str
    key: Mapping[str, str]
    values: npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class ModelResult:
    """Everything a model returns for one run.

    Attributes:
        model_id: Id of the model that produced the result.
        model_version: Version of that model.
        indicators: Description of every indicator in ``cells``.
        cells: Summary values per ``unit × group × service × time`` (core units only).
        samples: Per-sample values (may be empty). All have the same number of draws; index ``i``
            is the same joint draw in every cell (see :class:`CellSamples`).
        tables: Model-specific tables as rows of JSON-compatible values.
        diagnostics: JSON-compatible checks and messages.
        input_draws: The draws of every uncertain input (may be empty), with the same number of
            draws as ``samples``.
        without: For a scenario, the per-sample values of the **current situation** on the same
            joint draws, for every sampled cell (ADR 0017, "Differences"); the caller summarises
            them with the differences and does not store them. A scenario without changes is the
            current situation, so they are ``samples``. ``None`` when the model ran without a
            scenario, or does not compute them.
    """

    model_id: str
    model_version: str
    indicators: tuple[IndicatorSpec, ...]
    cells: tuple[ResultCell, ...]
    samples: tuple[CellSamples, ...] = ()
    tables: Mapping[str, tuple[Mapping[str, Any], ...]] = field(default_factory=dict)
    diagnostics: Mapping[str, Any] = field(default_factory=dict)
    input_draws: tuple[InputDraws, ...] = ()
    without: tuple[CellSamples, ...] | None = None

    def __post_init__(self) -> None:
        """Check that every cell uses a described indicator and that draws line up."""
        known = {i.id for i in self.indicators}
        if unknown := {c.indicator for c in self.cells} - known:
            raise ValueError(f"cells use undescribed indicators: {sorted(unknown)}")
        if len({len(s.values) for s in (*self.samples, *(self.without or ()))}) > 1:
            raise ValueError("all samples must have the same number of draws (joint draws)")
        counts = {len(s.values) for s in self.samples} | {len(d.values) for d in self.input_draws}
        if len(counts) > 1:
            raise ValueError("input draws and samples must have the same number of draws")
        object.__setattr__(self, "tables", MappingProxyType(dict(self.tables)))
        object.__setattr__(self, "diagnostics", MappingProxyType(dict(self.diagnostics)))


type ProgressFn = Callable[[float], None]
"""Called with the completed fraction in ``[0, 1]``. May raise to cancel the run."""

type ModelFn = Callable[[StudyArea, Any, Mapping[str, Any], int, ProgressFn], ModelResult]
"""``(study area, scenario, config, seed, progress) -> result``. Must be pure and seeded."""


@dataclass(frozen=True, slots=True)
class ModelSpec:
    """A registered model.

    Attributes:
        id: Model id recorded on every run (for example ``diagnostic-v0``).
        version: Semantic version; bump whenever outputs can change.
        description: One-line description.
        diagnostic: ``True`` for models that prove mechanics only and must never be read as
            research results.
        default_config: Configuration used when a run gives none.
        run: The model function.
        sample_dtype: Precision of stored samples (ADR 0008): ``float32`` unless the model
            needs ``float64``.
        indicators: The indicators the model returns. Non-deterministic ones are sampled for
            every ``unit × group × service`` (used to estimate the samples file size before a
            run starts; ``config["n_samples"]`` gives the number of draws).
        reads_parameter_set: ``True`` when the model needs :attr:`StudyArea.paper1` (the
            parameter set and the Paper 1 inputs); its runs record the parameter-set version
            (ADR 0021).
    """

    id: str
    version: str
    description: str
    diagnostic: bool
    default_config: Mapping[str, Any]
    run: ModelFn
    sample_dtype: Literal["float32", "float64"] = "float32"
    indicators: tuple[IndicatorSpec, ...] = ()
    reads_parameter_set: bool = False


class ModelRegistry:
    """Models available to runs, by id (Spec 00 §3, Run)."""

    def __init__(self) -> None:
        """Create an empty registry."""
        self._models: dict[str, ModelSpec] = {}

    def register(self, spec: ModelSpec) -> None:
        """Add a model.

        Raises:
            ValueError: If a model with the same id is already registered.
        """
        if spec.id in self._models:
            raise ValueError(f"model {spec.id!r} already registered")
        self._models[spec.id] = spec

    def get(self, model_id: str) -> ModelSpec:
        """Return the model with ``model_id``.

        Raises:
            KeyError: If no such model is registered.
        """
        try:
            return self._models[model_id]
        except KeyError:
            raise KeyError(f"unknown model {model_id!r}") from None

    def ids(self) -> tuple[str, ...]:
        """Return the registered model ids, sorted."""
        return tuple(sorted(self._models))


_REGISTRY: ModelRegistry | None = None


def get_registry() -> ModelRegistry:
    """Return the process-wide registry with the built-in models (Spec 01 §8.2)."""
    global _REGISTRY
    if _REGISTRY is None:
        from solidaritynode_core.service_gap.paper1 import PAPER1_SERVICE_GAP
        from solidaritynode_core.validation.diagnostic import DIAGNOSTIC_V0

        registry = ModelRegistry()
        registry.register(DIAGNOSTIC_V0)
        registry.register(PAPER1_SERVICE_GAP)
        _REGISTRY = registry
    return _REGISTRY
