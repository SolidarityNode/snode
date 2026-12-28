"""Runs: creation with an input hash, cached reuse, and execution in the worker (ADR 0017).

A run is **immutable** and records every reproducibility field: scenario id and version, data
package id and version, code version (git commit), model id and version, random seed and
configuration. Its lifecycle (``queued → running → succeeded | failed | cancelled``, progress,
error) lives in its job (ADR 0006). The **input hash** covers every recorded input that can change
the results: the scenario id and body, not the version number, name or description, and no
timestamps. Starting a run whose hash matches a succeeded run returns that run unless a rerun is
forced.

Results: per ``unit × group × service × time``, the **mean**, the **median** and the interval
bounds at the quantile levels of the run configuration (``interval_quantiles``, default 5 % and
95 %) in PostgreSQL (``run_results``), computed from the model's samples by
:func:`solidaritynode_core.uncertainty.summarise_result` (ADR 0017); per-sample values in Parquet
under ``results_dir`` (ADR 0008), model tables in ``run_tables``. Totals across units or groups
are computed from the samples, never by adding medians: the municipality totals of the additive
indicators (Spec 01 §4.5) are stored with the run as the table ``municipality_totals``, so they
stay available after the samples are deleted.

A scenario run of the Paper 1 model also gives its own effect: next to every value and total, the
value without the scenario on the same draws, and the median and interval of the draw-by-draw
differences (ADR 0017, "Differences"; #43).
Results are stored for **core units only** (OQ-28); units with an edge-effect warning are
flagged.
"""

from __future__ import annotations

import hashlib
import json
import logging
import platform
import secrets
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from solidaritynode_core.accessibility import BASELINE_WEIGHT_FORM
from solidaritynode_core.model import ModelResult, ModelSpec, StudyArea, UnitId, get_registry
from solidaritynode_core.model import Scenario as CoreScenario
from solidaritynode_core.scenarios import check_references
from solidaritynode_core.service_gap.paper1 import EFFECT_FACILITIES, EFFECT_SHARES
from solidaritynode_core.uncertainty import (
    DEFAULT_INTERVAL,
    CellEffect,
    TotalEffect,
    summarise_effects,
    summarise_result,
    summarise_total_effects,
    summarise_totals,
)
from sqlalchemy import Engine, Select, func, select, text
from sqlalchemy.orm import Session

from solidaritynode_backend.config import Settings
from solidaritynode_backend.jobs import JobContext, JobStatus, PostgresJobRunner
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import DataVersion, Job, Run, Scenario, ScenarioVersion
from solidaritynode_backend.schemas.scenario import ScenarioBody
from solidaritynode_backend.services.parameter_overrides import effective_set
from solidaritynode_backend.services.samples import (
    SamplesIntegrityError,
    as_stored,
    estimate_samples_bytes,
    inputs_path,
    verify_samples,
    write_inputs,
    write_samples,
)
from solidaritynode_backend.services.study_area import load_study_area

__all__ = [
    "BASELINE_MODEL_ID",
    "DEFAULT_MODEL_ID",
    "DEFAULT_SEED",
    "EFFECT_COLUMNS",
    "RUN_JOB_KIND",
    "TOTALS_TABLE",
    "CreatedRun",
    "ModelOutput",
    "RunInputError",
    "RunInputs",
    "choose_model",
    "create_run",
    "execute_run",
    "gives_own_effect",
    "input_hash",
    "model_output",
    "needs_companion",
    "new_facility_problems",
    "parameter_rows",
    "reference_problems",
    "result_diagnostics",
    "result_interval",
    "run_inputs",
    "same_content",
    "same_content_versions",
    "summary_rows",
    "total_rows",
    "weight_form",
]

DEFAULT_MODEL_ID = "diagnostic-v0"
"""Model of runs on packages without a parameter set, and of the companion runs that give the
travel times of a scenario (#78)."""
TOTALS_TABLE = "municipality_totals"
"""Run table of the municipality totals of the additive indicators (Spec 01 §4.5)."""
EFFECT_COLUMNS = (
    "baseline",
    "baseline_low",
    "baseline_high",
    "difference",
    "difference_low",
    "difference_high",
    "changed_share",
)
"""What a scenario run stores next to a value or a total (ADR 0017, "Differences"; #43): the
median and interval without the scenario, those of the draw-by-draw differences, and the share
of draws that change."""
OWN_EFFECT = "scenario_effect"
"""Key of a run's diagnostics: the run computed the effect of its scenario itself (#43)."""
BASELINE_MODEL_ID = "paper1-service-gap"
"""Model of every run on a package with a parameter set, with or without scenario changes
(#72, #78)."""
REFERENCE_PERIOD = "P1W"
"""Reference period of Paper 1 quantities (Spec 01 R4; OQ-24, OQ-25)."""
DEFAULT_SEED = 1
RUN_JOB_KIND = "run"

log = logging.getLogger("solidaritynode.runs")


class RunInputError(ValueError):
    """The run cannot start: the scenario does not resolve against the data version."""

    def __init__(self, problems: list[str]) -> None:
        """Keep the problems for the API response."""
        super().__init__("; ".join(problems))
        self.problems = problems


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()


def input_hash(fields: Mapping[str, Any]) -> str:
    """Return the SHA-256 of the canonical JSON of the run inputs (no timestamps)."""
    return hashlib.sha256(_canonical(dict(fields))).hexdigest()


def same_content_versions(scenario_id: uuid.UUID, version: int) -> Select[int]:
    """Select the versions of a scenario with the same body as ``version``, itself included.

    Runs of these versions give the same results (ADR 0017): name and description do not count.
    """
    body = (
        select(ScenarioVersion.body)
        .where(ScenarioVersion.scenario_id == scenario_id, ScenarioVersion.version == version)
        .scalar_subquery()
    )
    return select(ScenarioVersion.version).where(
        ScenarioVersion.scenario_id == scenario_id, ScenarioVersion.body == body
    )


def same_content(db: Session, a: Run, b: Run) -> bool:
    """Whether two runs of one scenario are of versions with the same body (ADR 0017)."""
    if a.is_baseline:  # every version of the current situation is the same empty overlay (ADR 0016)
        return True
    versions = db.scalars(same_content_versions(a.scenario_id, a.scenario_version))
    return b.scenario_version in versions.all()


def reference_problems(db: Session, body: ScenarioBody, data_version_id: int) -> list[str]:
    """Return references of ``body`` that do not resolve in a data version (closed or missing).

    Also the inputs a new facility lacks (:func:`new_facility_problems`).
    """
    area = load_study_area(db, data_version_id)
    return check_references(area, body.to_core("check", "check")) + new_facility_problems(
        db, body, data_version_id
    )


_COMPONENT_INPUTS = (
    ("uses_places", "places"),
    ("uses_staff_hours", "staff_hours_week"),
    ("uses_opening_hours", "opening_hours_week"),
)


def new_facility_problems(db: Session, body: ScenarioBody, data_version_id: int) -> list[str]:
    """The capacity inputs a new facility lacks for the Paper 1 model (#78; OQ-42, R15).

    On data with a parameter set, a new facility gives every input its service uses
    (``parameters/services.csv``), since capacity is the smallest of them; data without one
    need none.
    """
    config = {r["service_id"]: r for r in parameter_rows(db, data_version_id, "parameter_services")}
    problems: list[str] = []
    for facility in body.new_facilities:
        for service in facility.services:
            row = config.get(service.service_id)
            if row is None:
                continue
            problems.extend(
                msg(
                    f"scenario.new_facility_needs_{field}",
                    facility=facility.facility_id,
                    service=service.service_id,
                )
                for flag, field in _COMPONENT_INPUTS
                if str(row.get(flag, "")).lower() == "true" and getattr(service, field) is None
            )
    return problems


def has_changes(body: ScenarioBody) -> bool:
    """Whether a scenario changes anything relative to the current situation (ADR 0016)."""
    return bool(
        body.capacity_changes
        or body.new_facilities
        or body.network_changes.edge_changes
        or body.network_changes.new_edges
        or body.population_changes
        or body.severities
        or (body.closed_edges and body.closed_edges.edge_ids)
    )


def parameter_rows(db: Session, data_version_id: int, table: str) -> list[dict[str, Any]]:
    """Rows of a parameter-set table (``parameter_values``, ``parameter_services``) as stored."""
    return [
        dict(row[0])
        for row in db.execute(
            text(
                "SELECT properties FROM data_records WHERE data_version_id = :dv "
                "AND table_name = :t ORDER BY row_no"
            ),
            {"dv": data_version_id, "t": table},
        )
    ]


def choose_model(db: Session, body: ScenarioBody, data_version_id: int) -> str:
    """The model of a new run (#72, #78): Paper 1 with a parameter set, else the diagnostic one.

    Every run on a package with a ``parameters/`` layer uses :data:`BASELINE_MODEL_ID`, with or
    without scenario changes (the changes take effect in it, Spec 01 R28); a package without one
    uses :data:`DEFAULT_MODEL_ID`. ``body`` is kept for callers; the model no longer depends on
    it.
    """
    del body
    if not parameter_rows(db, data_version_id, "parameter_values"):
        return DEFAULT_MODEL_ID
    return BASELINE_MODEL_ID


def needs_companion(body: ScenarioBody, model_id: str) -> bool:
    """Whether a run also gets a ``diagnostic-v0`` companion run (#78).

    A Paper 1 run of a scenario with changes does: the companion gives the travel times to the
    nearest facility before and after the changes, the units that changed and the hand check,
    which explain the Paper 1 result (maintainer decision 2026-12-15). The baseline gets one at
    import (:func:`solidaritynode_backend.services.packages.import_package`).
    """
    return model_id != DEFAULT_MODEL_ID and has_changes(body)


def weight_form(run: Run) -> str | None:
    """The access weight form a run used (Spec 01 R10; OQ-3), ``None`` without access weights.

    Paper 1 runs recorded before the option existed used the Gaussian form.
    """
    if run.model_id != BASELINE_MODEL_ID:
        return None
    return str((run.config or {}).get("w_form", BASELINE_WEIGHT_FORM))


@dataclass(frozen=True, slots=True)
class CreatedRun:
    """Outcome of :func:`create_run`."""

    run: Run
    reused: bool


def baseline_runs(data_version_id: int, model_id: str, form: str) -> Select[Run]:
    """The succeeded runs of the current situation on a data version, newest first.

    Only those of ``model_id`` with the access weight ``form``: a run with the plain cut-off
    (Spec 01 R10) never stands for the current situation of other runs. A run that recorded no
    form counts as Gaussian.
    """
    return (
        select(Run)
        .join(Job, Job.id == Run.job_id)
        .where(
            Run.is_baseline,
            Run.data_version_id == data_version_id,
            Run.model_id == model_id,
            func.coalesce(Run.config["w_form"].as_string(), BASELINE_WEIGHT_FORM) == form,
            Job.status == JobStatus.SUCCEEDED,
        )
        .order_by(Run.created_at.desc())
    )


def draw_seed() -> int:
    """Draw a random seed in ``[0, 2^31)`` for a run that was given none (it is recorded)."""
    return secrets.randbelow(2**31)


def execution_environment() -> dict[str, str]:
    """Return the versions that executed a run (metadata only, not in the input hash).

    ``solidaritynode`` is the platform version (the ``VERSION`` file, docs/releasing.md).
    """
    import numpy

    import solidaritynode_backend

    return {
        "solidaritynode": solidaritynode_backend.__version__,
        "python": platform.python_version(),
        "numpy": numpy.__version__,
        "platform": platform.platform(terse=True),
    }


@dataclass(frozen=True, slots=True)
class RunInputs:
    """What a run of a scenario body computes with, besides the body and the data version.

    A run and a preview (ADR 0017) both take it from :func:`run_inputs`, so they give the same
    numbers. ``parameter_fields`` are the parameter-set columns of a run (empty for a model that
    does not read the parameter set).
    """

    model: ModelSpec
    seed: int
    seed_source: str
    config: dict[str, Any]
    parameter_fields: dict[str, Any]


def run_inputs(
    db: Session,
    settings: Settings,
    body: ScenarioBody,
    data_version: DataVersion,
    *,
    seed: int | None,
    config: Mapping[str, Any] | None,
    model_id: str | None = None,
) -> RunInputs:
    """Check a scenario body against the data and settle model, seed, configuration, parameters.

    The arguments and the refusals are those of :func:`create_run`.

    Raises:
        RunInputError: See :func:`create_run`.
    """
    seed_source = "given"
    if seed is None:
        seed, seed_source = draw_seed(), "drawn"
    if problems := reference_problems(db, body, data_version.id):
        raise RunInputError(problems)
    model = get_registry().get(model_id or choose_model(db, body, data_version.id))
    given = dict(config or {})
    if "w_form" not in model.default_config:  # no access weight: the option has no meaning
        form = given.pop("w_form", BASELINE_WEIGHT_FORM)
        if form != BASELINE_WEIGHT_FORM and model_id is None:
            raise RunInputError([msg("run.no_weight_form", model=model.id)])
    full_config = {
        **model.default_config,
        "step_delay_s": settings.diagnostic_step_delay_s,
        "interval_quantiles": list(settings.interval_quantiles()),
        **given,
    }
    parameter_fields: dict[str, Any] = {}
    if model.reads_parameter_set:
        if not parameter_rows(db, data_version.id, "parameter_values"):
            raise RunInputError([msg("run.no_parameter_set", version=data_version.version)])
        effective = effective_set(db, data_version)
        parameter_fields = {
            "parameter_set_version": effective.version,
            "parameter_set_sha256": effective.sha256,
            "parameter_override_set": effective.override_set,
            "reference_period": REFERENCE_PERIOD,
        }
    return RunInputs(model, seed, seed_source, full_config, parameter_fields)


def create_run(
    db: Session,
    settings: Settings,
    scenario: Scenario,
    version: ScenarioVersion,
    data_version: DataVersion,
    *,
    seed: int | None = DEFAULT_SEED,
    config: Mapping[str, Any] | None = None,
    created_by: int | None = None,
    force: bool = False,
    model_id: str | None = None,
) -> CreatedRun:
    """Queue a run, or return the succeeded run with the same input hash (caller commits).

    The returned run may belong to another version of the scenario with the same body; a new run
    records ``version``.

    ``model_id=None`` chooses the model (:func:`choose_model`). A model that reads the parameter
    set records its version, its SHA-256 and the reference period (ADR 0021, Spec 01 R32).
    ``seed=None`` draws a seed and records it (``seed_source = "drawn"``); the number of draws is
    recorded in the configuration (``n_samples``), as is the form of the access weight
    (``w_form``, Spec 01 R10); a model without access weights records no form: a companion run
    (``model_id`` given) leaves it out, and a run whose chosen model has none is refused. A
    matching succeeded run is reused only if its
    samples file is present and passes its SHA-256 check; otherwise the new run records why it
    was not reused (``reuse_refused``) and runs again.

    Raises:
        RunInputError: If the scenario references closed or missing features of the data
            version (reported, never silently dropped), or asks for a weight form the model does
            not have.
    """
    body = ScenarioBody.model_validate(version.body)
    inputs = run_inputs(
        db, settings, body, data_version, seed=seed, config=config, model_id=model_id
    )
    model, full_config, parameter_fields = inputs.model, inputs.config, inputs.parameter_fields
    fields = {
        # The content, not the version: a new name or description reuses the run (ADR 0017, #118).
        "scenario_id": str(scenario.id),
        "scenario_body": version.body,
        "package_id": data_version.package_id,
        "package_version": data_version.version,
        "package_manifest_sha256": data_version.manifest_sha256,
        "code_version": settings.git_commit,
        "model_id": model.id,
        "model_version": model.version,
        "seed": inputs.seed,
        "config": full_config,
    }
    # ADR 0021: the hash of what is drawn enters the input hash, not the set's version, so an
    # override that only corrects a source reuses the earlier run (#120).
    fields.update(
        {
            k: v
            for k, v in parameter_fields.items()
            if k in ("parameter_set_sha256", "reference_period")
        }
    )
    digest = input_hash(fields)
    reuse_refused = None
    if not force:
        # Newest first: a run that replaced a damaged one is found before it.
        matches = db.scalars(
            select(Run)
            .join(Job, Job.id == Run.job_id)
            .where(Run.input_hash == digest, Job.status == "succeeded")
            .order_by(Run.created_at.desc())
        ).all()
        refused: list[str] = []
        for existing in matches:
            if existing.samples_path is None:
                return CreatedRun(existing, reused=True)
            if existing.samples_deleted_at is not None:
                # Deleted by the retention check, not damaged: reuse the run and recompute its
                # samples into it (ADR 0017, "Retention of samples").
                from solidaritynode_backend.services.retention import request_recompute

                request_recompute(db, existing, created_by)
                return CreatedRun(existing, reused=True)
            try:
                verify_samples(existing.samples_path, existing.samples_sha256, str(existing.id))
            except SamplesIntegrityError as exc:
                refused.append(msg("run.reuse_refused_item", run=existing.id, detail=exc))
                continue
            return CreatedRun(existing, reused=True)
        if refused:
            reuse_refused = msg("run.reuse_refused", details="; ".join(refused))
            log.warning("%s", reuse_refused)
    run_id = uuid.uuid4()
    # Estimate the samples file before the run starts; a run above the limit is still queued, and
    # the run page warns (ADR 0008).
    estimate = estimate_samples_bytes(
        db, model, data_version.id, int(full_config.get("n_samples", 0))
    )
    limit = int(settings.samples_warn_mb * 1_000_000)
    if estimate > limit:
        log.warning(
            "run %s: samples file estimated at %d bytes, above the limit of %d bytes",
            run_id,
            estimate,
            limit,
        )
    job_id = PostgresJobRunner(db).submit(RUN_JOB_KIND, {"run_id": str(run_id)})
    run = Run(
        id=run_id,
        scenario_id=scenario.id,
        scenario_version=version.version,
        data_version_id=data_version.id,
        package_id=data_version.package_id,
        package_version=data_version.version,
        code_version=settings.git_commit,
        model_id=model.id,
        model_version=model.version,
        seed=inputs.seed,
        config=full_config,
        input_hash=digest,
        is_baseline=scenario.is_baseline,
        job_id=uuid.UUID(job_id),
        created_by=created_by,
        seed_source=inputs.seed_source,
        reuse_refused=reuse_refused,
        **parameter_fields,
        samples_estimate_bytes=estimate,
        samples_limit_bytes=limit,
    )
    db.add(run)
    db.flush()
    return CreatedRun(run, reused=False)


@dataclass(frozen=True, slots=True)
class ModelOutput:
    """What one execution of a model produced, with what is needed to store it."""

    result: ModelResult
    model: ModelSpec
    area_roles: Mapping[str, str]
    warned: frozenset[str]
    config: Mapping[str, Any]
    metadata: Mapping[str, str]

    @property
    def own_effect(self) -> bool:
        """Whether the result holds the current situation on the same draws (#43)."""
        return self.result.without is not None


def gives_own_effect(diagnostics: Mapping[str, Any] | None) -> bool:
    """Whether a run or preview with these diagnostics stores the effect of its scenario (#43).

    Runs of the current situation, of ``diagnostic-v0`` (which stores exact values without the
    scenario) and of earlier versions of the Paper 1 model do not.
    """
    return bool((diagnostics or {}).get(OWN_EFFECT))


def warned_units(db: Session, data_version_id: int) -> frozenset[str]:
    """The units of a data version with an edge-effect warning (OQ-28)."""
    return frozenset(
        row[0]
        for row in db.execute(
            text("SELECT DISTINCT unit_id FROM data_warnings WHERE data_version_id = :dv"),
            {"dv": data_version_id},
        )
    )


def model_output(
    ctx: JobContext,
    model: ModelSpec,
    area: StudyArea,
    scenario: CoreScenario,
    config: Mapping[str, Any],
    seed: int,
    *,
    warned: frozenset[str],
    metadata: Mapping[str, str],
    is_baseline: bool = False,
) -> ModelOutput:
    """Execute ``model`` on ``area`` with ``scenario``, reporting progress to ``ctx``.

    The one place where the worker calls a model: for runs, samples recomputes and previews.
    ``is_baseline``: a run of the current situation itself, which has no scenario and so no
    effect of one; a scenario without changes has differences of 0 (#43).
    """
    delay = float(config.get("step_delay_s", 0))

    def progress(fraction: float) -> None:
        ctx.progress(fraction)
        if delay and fraction < 1.0:
            time.sleep(delay)

    model_config = {k: v for k, v in config.items() if k in model.default_config}
    result = model.run(area, scenario, model_config, seed, progress)
    if is_baseline:
        tables = {k: v for k, v in result.tables.items() if k not in _EFFECT_TABLES}
        result = replace(result, without=None, tables=tables)
    return ModelOutput(
        result=result,
        model=model,
        area_roles={str(u): str(r) for u, r in area.unit_roles.items()},
        warned=warned,
        config=config,
        metadata=metadata,
    )


_EFFECT_TABLES = (EFFECT_FACILITIES, EFFECT_SHARES)


def _effect_values(effect: CellEffect | TotalEffect) -> dict[str, float | None]:
    """The :data:`EFFECT_COLUMNS` of a value or a total."""
    b, d = effect.without, effect.difference
    values = (
        *((b.median, b.low, b.high) if b else (None,) * 3),
        *((d.median, d.low, d.high, d.changed_share) if d else (None,) * 4),
    )
    return dict(zip(EFFECT_COLUMNS, values, strict=True))


def result_interval(config: Mapping[str, Any]) -> tuple[float, ...]:
    """The quantile levels of the interval bounds in a run configuration (ADR 0017).

    Runs recorded before ``interval_quantiles`` existed used the model's 5 % / 95 % bounds.
    """
    return tuple(config.get("interval_quantiles", DEFAULT_INTERVAL))


def summary_rows(out: ModelOutput, stored: ModelResult) -> list[dict[str, Any]]:
    """Summary values per ``unit × group × service × time × indicator``, core units only (OQ-28).

    Args:
        out: The execution.
        stored: Its result with the samples at their stored precision
            (:func:`~solidaritynode_backend.services.samples.as_stored`), so the statistics can
            be reproduced exactly from the samples file.

    A scenario run also gives the :data:`EFFECT_COLUMNS` of every value (#43); other runs give
    only ``baseline``, when their model computes it.
    """
    interval = result_interval(out.config)
    if out.own_effect:
        summaries = [
            (x.cell, x.summary, _effect_values(e)) for x, e in summarise_effects(stored, interval)
        ]
    else:
        summaries = [
            (x.cell, x.summary, {**dict.fromkeys(EFFECT_COLUMNS), "baseline": x.cell.baseline})
            for x in summarise_result(stored, interval)
        ]
    return [
        {
            "unit_id": c.unit,
            "group_id": c.group,
            "service_id": c.service,
            "time_label": c.time,
            "indicator": c.indicator,
            "mean": s.mean if s else None,
            "median": s.median if s else None,
            "low": s.low if s else None,
            "high": s.high if s else None,
            **effect,
            "edge_effect_warning": c.unit in out.warned,
        }
        for c, s, effect in summaries
        if out.area_roles.get(c.unit) == "core"
    ]


def total_rows(out: ModelOutput, stored: ModelResult) -> list[dict[str, Any]]:
    """Municipality totals, draw by draw over the core units (Spec 01 §4.5; ADR 0017).

    A scenario run also gives the :data:`EFFECT_COLUMNS` of every total: the units are summed in
    each draw, then the difference is taken (#43). ``stored`` as in :func:`summary_rows`.
    """
    core = sorted(UnitId(u) for u, role in out.area_roles.items() if role == "core")
    if not core:
        return []
    interval = result_interval(out.config)
    if out.own_effect:
        totals = [
            (x.total, _effect_values(x)) for x in summarise_total_effects(stored, core, interval)
        ]
    else:
        totals = [(t, {}) for t in summarise_totals(stored, core, interval)]
    return [
        {
            "indicator": t.indicator,
            "group_id": t.group,
            "service_id": t.service,
            "time_label": t.time,
            "mean": t.summary.mean if t.summary else None,
            "median": t.summary.median if t.summary else None,
            "low": t.summary.low if t.summary else None,
            "high": t.summary.high if t.summary else None,
            **effect,
            "n_samples": t.summary.n_samples if t.summary else None,
            "units": len(t.units),
            "missing_units": list(t.missing_units),
        }
        for t, effect in totals
    ]


def result_diagnostics(out: ModelOutput) -> dict[str, Any]:
    """The diagnostics of an execution, as stored with a run or a preview."""
    return {
        **out.result.diagnostics,
        "diagnostic_model": out.model.diagnostic,
        **({OWN_EFFECT: True} if out.own_effect else {}),
    }


def indicator_rows(result: ModelResult) -> list[dict[str, Any]]:
    """The indicators of a result, as stored with it."""
    return [
        {
            "id": i.id,
            "label": i.label,
            "unit": i.unit,
            "deterministic": i.deterministic,
            "group_dependent": i.group_dependent,
            "better": i.better,
            "additive": i.additive,
        }
        for i in result.indicators
    ]


def run_model(
    engine: Engine,
    settings: Settings,
    ctx: JobContext,
    run_id: uuid.UUID,
    *,
    require_same_code: bool = True,
) -> ModelOutput:
    """Execute a run's model with its recorded scenario version, data, configuration and seed.

    Args:
        engine: Database engine (the handler opens its own sessions).
        settings: Platform settings (code version, results directory).
        ctx: The job context, for progress.
        run_id: The run to execute.
        require_same_code: Refuse when the worker's code version differs from the recorded one
            (a queued run). A samples recompute sets ``False``: it is checked against the run's
            recorded SHA-256 instead (ADR 0017, "Retention of samples").

    Raises:
        RuntimeError: If the run or its scenario version is missing, or the code (when required)
            or model version differs from the recorded one.
    """
    with Session(engine) as db:
        run = db.get(Run, run_id)
        if run is None:
            raise RuntimeError(f"run {run_id} not found")
        version = db.get(ScenarioVersion, (run.scenario_id, run.scenario_version))
        if version is None:
            raise RuntimeError("scenario version not found")
        area = load_study_area(db, run.data_version_id, run.parameter_override_set or 0)
        warned = warned_units(db, run.data_version_id)
        model_id, seed, config, name = run.model_id, run.seed, dict(run.config), version.name
        package_id, package_version = run.package_id, run.package_version
        data_version_id = run.data_version_id
        body = ScenarioBody.model_validate(version.body)
        code_version, model_version = run.code_version, run.model_version
        is_baseline = run.is_baseline
    if require_same_code and code_version != settings.git_commit:
        raise RuntimeError(
            msg("run.queued_other_code", queued=code_version, current=settings.git_commit)
        )
    model = get_registry().get(model_id)
    if model.version != model_version:
        raise RuntimeError(
            msg(
                "run.queued_other_model",
                model=model_id,
                queued=model_version,
                current=model.version,
            )
        )
    return model_output(
        ctx,
        model,
        area,
        body.to_core(str(run_id), name),
        config,
        seed,
        warned=warned,
        metadata={
            "run_id": str(run_id),
            "model_id": model.id,
            "model_version": model.version,
            "package_id": package_id,
            "package_version": package_version,
            "data_version_id": str(data_version_id),
        },
        is_baseline=is_baseline,
    )


def samples_file(settings: Settings, run_id: uuid.UUID) -> Path:
    """Return where a run's samples file lives (ADR 0008)."""
    return settings.results_dir / "runs" / str(run_id) / "samples.parquet"


def execute_run(
    engine: Engine, settings: Settings, ctx: JobContext, payload: Mapping[str, Any]
) -> None:
    """Worker handler of job kind ``run``: run the model and store the results.

    Raises:
        RuntimeError: If the worker's code or model version differs from the recorded one (the
            run could not be reproduced faithfully).
    """
    run_id = uuid.UUID(str(payload["run_id"]))
    out = run_model(engine, settings, ctx, run_id)
    result, model = out.result, out.model

    # Summary statistics come from the samples, at the run's recorded quantile levels (ADR 0017)
    # and at their stored precision (ADR 0008), so they can be reproduced exactly from the file.
    stored_result = as_stored(result, model.sample_dtype)
    rows = [{"run_id": run_id, **row} for row in summary_rows(out, stored_result)]
    totals = total_rows(out, stored_result)
    samples_path = samples_file(settings, run_id)
    samples_sha256 = None
    inputs_sha256 = None
    if result.samples:
        samples_sha256 = write_samples(result, samples_path, out.metadata, model.sample_dtype)
        # The draws of every input, next to the samples (R26; #75).
        inputs_sha256 = write_inputs(result, inputs_path(samples_path), out.metadata)
    with Session(engine) as db, db.begin():
        if rows:
            db.execute(
                text(
                    "INSERT INTO run_results (run_id, unit_id, group_id, service_id, time_label, "
                    f"indicator, mean, median, low, high, {', '.join(EFFECT_COLUMNS)}, "
                    "edge_effect_warning) VALUES "
                    "(:run_id, :unit_id, :group_id, :service_id, :time_label, :indicator, :mean, "
                    f":median, :low, :high, {', '.join(f':{c}' for c in EFFECT_COLUMNS)}, "
                    ":edge_effect_warning)"
                ),
                rows,
            )
        tables = dict(result.tables)
        if totals:
            tables[TOTALS_TABLE] = tuple(totals)
        for table, table_rows in tables.items():
            db.execute(
                text(
                    "INSERT INTO run_tables (run_id, table_name, rows) "
                    "VALUES (:run_id, :name, CAST(:rows AS jsonb))"
                ),
                {"run_id": run_id, "name": table, "rows": json.dumps(list(table_rows))},
            )
        stored = db.get(Run, run_id)
        assert stored is not None
        stored.indicators = indicator_rows(result)
        stored.diagnostics = result_diagnostics(out)
        stored.samples_path = str(samples_path) if result.samples else None
        stored.environment = execution_environment()
        stored.samples_sha256 = samples_sha256
        stored.inputs_sha256 = inputs_sha256
        stored.samples_written_at = datetime.now(UTC) if result.samples else None
