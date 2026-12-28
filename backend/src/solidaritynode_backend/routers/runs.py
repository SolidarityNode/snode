"""Runs: start (as background jobs), follow, cancel, read results, compare and export.

Request handlers never compute: starting a run only queues a job for the worker (AGENTS.md,
ADR 0006). Runs are immutable and record every reproducibility field (ADR 0017). Results are
visible to whoever may see the run's scenario. Comparison is allowed between runs on the same
data version, or between two runs of the same scenario across data versions (labelled as such).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from solidaritynode_core.accessibility import BASELINE_WEIGHT_FORM
from solidaritynode_core.model import TransportMode, get_registry
from solidaritynode_core.validation import NearestRoute
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from solidaritynode_backend.auth import CurrentUser, Principal, require_role
from solidaritynode_backend.config import Settings, get_settings
from solidaritynode_backend.db import get_session
from solidaritynode_backend.jobs import JobStatus, PostgresJobRunner
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import DataVersion, Job, Run, Scenario, ScenarioVersion, User
from solidaritynode_backend.routers.scenarios import can_edit, can_view, get_visible
from solidaritynode_backend.schemas.api import (
    BufferWarningOut,
    ChangedUnitOut,
    CompareOut,
    CompareRow,
    DifferenceKind,
    IndicatorOut,
    IntervalOut,
    KeepIn,
    NearestRouteOut,
    ResultRow,
    ResultSummaryOut,
    RunIn,
    RunOut,
    TotalRow,
    UnitRouteOut,
    UnitRoutesOut,
)
from solidaritynode_backend.schemas.scenario import ScenarioBody
from solidaritynode_backend.services.differences import (
    cell_key,
    other_differences,
    run_differences,
)
from solidaritynode_backend.services.export import export_csv, export_gpkg, with_samples
from solidaritynode_backend.services.parameter_overrides import effective_set
from solidaritynode_backend.services.parameter_set import buffer_limit_warning
from solidaritynode_backend.services.retention import expires_at, request_recompute, samples_state
from solidaritynode_backend.services.runs import (
    BASELINE_MODEL_ID,
    DEFAULT_MODEL_ID,
    EFFECT_COLUMNS,
    TOTALS_TABLE,
    RunInputError,
    baseline_runs,
    create_run,
    gives_own_effect,
    needs_companion,
    same_content,
    same_content_versions,
    weight_form,
)
from solidaritynode_backend.services.samples import (
    SamplesIntegrityError,
    inputs_path,
    verify_samples,
)
from solidaritynode_backend.services.unit_routes import UnknownRouteServiceError, unit_routes

router = APIRouter(prefix="/runs", tags=["runs"])

Db = Annotated[Session, Depends(get_session)]
Config = Annotated[Settings, Depends(get_settings)]


def inputs_refused(exc: RunInputError, data_version: DataVersion) -> HTTPException:
    """The 422 answer when a run or a preview cannot start, with every problem."""
    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        {
            "message": msg("error.scenario_mismatch_in", version=data_version.version),
            "problems": exc.problems,
        },
    )


def _travel_times_run(db: Session, run: Run) -> uuid.UUID | None:
    """The ``diagnostic-v0`` companion of a Paper 1 run with the same scenario and data (#78).

    Its travel times to the nearest facility, before and after the scenario, explain the Paper 1
    result; ``None`` for a diagnostic run or when there is none. It may have been computed for
    another version of the scenario with the same content (ADR 0017).
    """
    if run.model_id == DEFAULT_MODEL_ID:
        return None
    return db.scalar(
        select(Run.id)
        .where(
            Run.scenario_id == run.scenario_id,
            Run.scenario_version.in_(same_content_versions(run.scenario_id, run.scenario_version)),
            Run.data_version_id == run.data_version_id,
            Run.model_id == DEFAULT_MODEL_ID,
        )
        .order_by(Run.created_at.desc())
        .limit(1)
    )


def run_out(
    db: Session,
    run: Run,
    user: Principal,
    *,
    reused: bool = False,
    requested_version: int | None = None,
) -> RunOut:
    """Build the API view of a run; ``requested_version`` is the version it was reused for."""
    job = db.get(Job, run.job_id)
    assert job is not None
    db.refresh(job)
    version = db.get(ScenarioVersion, (run.scenario_id, run.scenario_version))
    scenario = db.get(Scenario, run.scenario_id)
    assert version is not None
    assert scenario is not None
    creator = db.get(User, run.created_by) if run.created_by else None
    warned = sorted(
        {
            r[0]
            for r in db.execute(
                text("SELECT unit_id FROM data_warnings WHERE data_version_id = :dv"),
                {"dv": run.data_version_id},
            )
        }
    )
    try:
        diagnostic = get_registry().get(run.model_id).diagnostic
    except KeyError:
        diagnostic = True
    status_ = JobStatus(job.status)
    settings = get_settings()
    return RunOut(
        id=run.id,
        scenario_id=run.scenario_id,
        scenario_version=run.scenario_version,
        scenario_name=version.name,
        is_baseline=run.is_baseline,
        data_version_id=run.data_version_id,
        package_id=run.package_id,
        package_version=run.package_version,
        code_version=run.code_version,
        model_id=run.model_id,
        model_version=run.model_version,
        diagnostic=diagnostic,
        seed=run.seed,
        config=run.config,
        input_hash=run.input_hash,
        status=status_.value,
        progress=job.progress,
        error=job.error,
        created_at=run.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_by=creator.name if creator else None,
        reused=reused,
        reused_for_version=requested_version
        if reused and requested_version != run.scenario_version
        else None,
        indicators=[_indicator(run.model_id, i) for i in run.indicators or []],
        diagnostics=run.diagnostics,
        edge_effect_units=warned,
        can_cancel=not status_.finished
        and (user.is_admin or (user.can_edit and run.created_by == user.id)),
        w_form=weight_form(run),
        interval_quantiles=(run.config or {}).get("interval_quantiles"),
        samples_sha256=run.samples_sha256,
        samples_estimate_bytes=run.samples_estimate_bytes,
        samples_limit_bytes=run.samples_limit_bytes,
        seed_source=run.seed_source,
        code_version_dirty=run.code_version in ("", "unknown")
        or run.code_version.endswith("-dirty"),
        environment=run.environment,
        reuse_refused=run.reuse_refused,
        all_residents=get_registry().get(run.model_id).reads_parameter_set,
        inputs_sha256=run.inputs_sha256,
        parameter_set_version=run.parameter_set_version,
        parameter_set_sha256=run.parameter_set_sha256,
        buffer_warning=_buffer_warning(db, run),
        reference_period=run.reference_period,
        unit_type=_unit_type(db, run),
        samples_state=samples_state(db, run),
        samples_expires_at=expires_at(run, settings),
        samples_deleted_at=run.samples_deleted_at,
        samples_keep=run.samples_keep,
        samples_retention_days=settings.samples_retention_days,
        travel_times_run_id=_travel_times_run(db, run),
    )


def _buffer_warning(db: Session, run: Run) -> BufferWarningOut | None:
    """The buffer warning of a run that reads the parameter set (Spec 01 R2; OQ-28)."""
    if run.parameter_set_sha256 is None:
        return None
    data_version = db.get(DataVersion, run.data_version_id)
    if data_version is None:
        return None
    rows = effective_set(db, data_version, run.parameter_override_set or 0).values
    warning = buffer_limit_warning(data_version.manifest, rows)
    if warning is None:
        return None
    return BufferWarningOut(limit_min=warning.limit_min, t0_max_min=warning.t0_max_min)


def _unit_type(db: Session, run: Run) -> Literal["postal_code", "local_community", "spatial_unit"]:
    dv = db.get(DataVersion, run.data_version_id)
    value = (dv.manifest if dv else {}).get("spatial_unit_type")
    if value in ("postal_code", "local_community"):
        return value  # type: ignore[no-any-return]
    return "spatial_unit"


def _indicator(model_id: str, stored: dict[str, Any]) -> IndicatorOut:
    """An indicator as stored with the run; ``better`` from the model registry when absent."""
    out = IndicatorOut(**stored)
    if out.better is None:
        try:
            spec = next(
                (i for i in get_registry().get(model_id).indicators if i.id == out.id), None
            )
        except KeyError:
            spec = None
        if spec is not None:
            out.better = spec.better
            out.additive = out.additive or spec.additive
    return out


def get_visible_run(db: Session, run_id: uuid.UUID, user: Principal) -> Run:
    """Return a run whose scenario the user may see, or raise 404."""
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.run_not_found"))
    scenario = db.get(Scenario, run.scenario_id)
    if scenario is None or not (can_view(scenario, user) or (user.is_admin)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.run_not_found"))
    return run


@router.post(
    "",
    response_model=RunOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"description": "A succeeded run with the same inputs was reused", "model": RunOut},
        422: {"description": "The scenario does not resolve against the data version"},
    },
)
def start_run(
    body: RunIn, user: CurrentUser, db: Db, settings: Config, response: Response
) -> RunOut:
    """Queue a run of a scenario version on a data version (defaults: latest, active).

    If a succeeded run has the same input hash it is returned (``reused``) unless ``force``. It
    may have been computed for another version of the scenario with the same content;
    ``reused_for_version`` then names the version that was asked for.
    """
    scenario = get_visible(db, body.scenario_id, user)
    if not (can_edit(scenario, user) or (scenario.is_baseline and user.can_edit)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, msg("error.only_owner_run"))
    version = db.get(
        ScenarioVersion, (scenario.id, body.scenario_version or scenario.latest_version)
    )
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.scenario_version_not_found"))
    if body.data_version_id is not None:
        dv = db.get(DataVersion, body.data_version_id)
    else:
        dv = db.scalar(select(DataVersion).where(DataVersion.active))
    if dv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.data_version_not_found"))
    config = body.config.model_dump(exclude_none=True)
    try:
        created = create_run(
            db,
            settings,
            scenario,
            version,
            dv,
            seed=body.seed,
            config=config,
            created_by=user.id,
            force=body.force,
        )
        scenario_body = ScenarioBody.model_validate(version.body)
        if needs_companion(scenario_body, created.run.model_id):
            # The travel times that explain the result, without traffic and parking (#78).
            create_run(
                db,
                settings,
                scenario,
                version,
                dv,
                seed=body.seed,
                config=config,
                created_by=user.id,
                force=body.force,
                model_id=DEFAULT_MODEL_ID,
            )
    except RunInputError as exc:
        raise inputs_refused(exc, dv) from None
    db.commit()
    if created.reused:
        response.status_code = status.HTTP_200_OK
    return run_out(db, created.run, user, reused=created.reused, requested_version=version.version)


@router.get("", response_model=list[RunOut])
def list_runs(
    user: CurrentUser,
    db: Db,
    scenario_id: Annotated[uuid.UUID | None, Query()] = None,
    data_version_id: Annotated[int | None, Query()] = None,
    baseline: Annotated[bool | None, Query()] = None,
) -> list[RunOut]:
    """List visible runs, newest first."""
    query = select(Run).order_by(Run.created_at.desc())
    if scenario_id:
        query = query.where(Run.scenario_id == scenario_id)
    if data_version_id:
        query = query.where(Run.data_version_id == data_version_id)
    if baseline is not None:
        query = query.where(Run.is_baseline == baseline)
    out = []
    for run in db.scalars(query.limit(200)):
        scenario = db.get(Scenario, run.scenario_id)
        if scenario and (can_view(scenario, user) or user.is_admin):
            out.append(run_out(db, run, user))
    return out


@router.get("/{run_id}", response_model=RunOut)
def get_run(run_id: uuid.UUID, user: CurrentUser, db: Db) -> RunOut:
    """Return a run with its status and progress."""
    return run_out(db, get_visible_run(db, run_id, user), user)


@router.post("/{run_id}/cancel", response_model=RunOut)
def cancel_run(run_id: uuid.UUID, user: CurrentUser, db: Db) -> RunOut:
    """Cancel a queued run at once, or a running one at its next progress step."""
    run = get_visible_run(db, run_id, user)
    if not (user.is_admin or (user.can_edit and run.created_by == user.id)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, msg("error.only_starter_cancel"))
    PostgresJobRunner(db).cancel(str(run.job_id))
    db.commit()
    return run_out(db, run, user)


def _require_succeeded(db: Session, run: Run) -> None:
    job = db.get(Job, run.job_id)
    if job is None or job.status != JobStatus.SUCCEEDED:
        raise HTTPException(status.HTTP_409_CONFLICT, msg("error.no_results"))


def _baseline_run(db: Session, run: Run) -> Run | None:
    """The run without the scenario that ``run`` is compared with; ``None`` when there is none.

    Among the succeeded baseline runs of the same model on the same data version (#72), the
    latest one with the same parameter set, seed, draws and model version, or else the latest
    one (#43). The page of a run that does not store its own effect uses it too (#356).

    A run with the plain cut-off (Spec 01 R10) never stands for the current situation of other
    runs. A scenario run is compared with a run of its own weight form, so the difference shows
    the scenario; a cut-off run of the current situation with the Gaussian one, so the
    difference shows the form (OQ-43 decision 5).
    """
    form = BASELINE_WEIGHT_FORM if run.is_baseline else weight_form(run) or BASELINE_WEIGHT_FORM
    candidates = db.scalars(baseline_runs(run.data_version_id, run.model_id, form)).all()
    same = (c for c in candidates if not other_differences(run, c))
    return next(same, candidates[0] if candidates else None)


def _difference_kind(deterministic: bool, paired: bool) -> DifferenceKind:
    """How a difference is taken (ADR 0017, "Differences"): ``paired`` when the draws are."""
    if deterministic:
        return "exact"
    return "draws" if paired else "medians"


_NO_CHANGE = 1e-9
"""Smallest difference that is shown as a change, where the draws are not compared."""


def difference_fields(
    kind: DifferenceKind,
    a: float | None,
    b: float | None,
    drawn: Mapping[str, float | None] | None = None,
) -> dict[str, Any]:
    """The fields of a difference in the API (ADR 0017, "Differences"; #43).

    Args:
        kind: How it is taken; ``draws`` reads ``drawn``, the others subtract the medians.
        a: Median with the scenario (or of run A).
        b: Median without it (or of run B).
        drawn: ``difference``, its bounds and ``changed_share`` of the draw-by-draw difference.
    """
    empty = dict.fromkeys(("difference_low", "difference_high", "changed_share"))
    if kind == "draws":
        if drawn is None or drawn["difference"] is None:
            return {**empty, "difference": None, "difference_kind": None, "changed": False}
        return {
            **{k: drawn[k] for k in ("difference", *empty)},
            "difference_kind": kind,
            "changed": bool(drawn["changed_share"]),
        }
    if a is None or b is None:
        return {**empty, "difference": None, "difference_kind": None, "changed": False}
    return {
        **empty,
        "difference": a - b,
        "difference_kind": kind,
        "changed": abs(a - b) > _NO_CHANGE,
    }


def stored_rows(
    rows: Iterable[Mapping[str, Any]],
    indicators: Iterable[Mapping[str, Any]] | None,
    diagnostics: Mapping[str, Any] | None,
) -> list[ResultRow]:
    """The stored values of a run or a preview, with the difference its scenario makes.

    Args:
        rows: Rows with the columns of ``run_results`` and ``unit_name``.
        indicators: The indicators stored with it.
        diagnostics: Its diagnostics.
    """
    exact = {i["id"] for i in indicators or [] if i["deterministic"]}
    own = gives_own_effect(diagnostics)
    out = []
    for row in rows:
        values = {k: v for k, v in row.items() if k not in EFFECT_COLUMNS}
        b = row["baseline"]  # an exact value without the scenario has no range of its own
        kind = _difference_kind(row["indicator"] in exact, own)
        out.append(
            ResultRow(
                **values,
                baseline=b,
                baseline_low=b if row["baseline_low"] is None else row["baseline_low"],
                baseline_high=b if row["baseline_high"] is None else row["baseline_high"],
                **difference_fields(kind, row["median"], b, row),
            )
        )
    return out


def _results(
    db: Session,
    run: Run,
    group: str | None = None,
    service: str | None = None,
    indicator: str | None = None,
) -> list[ResultRow]:
    rows = db.execute(
        text(
            f"""
            SELECT r.unit_id, coalesce(f.properties->>'name', r.unit_id) AS unit_name,
                   r.group_id, r.service_id, r.time_label, r.indicator, r.mean, r.median, r.low,
                   r.high, {", ".join(f"r.{c}" for c in EFFECT_COLUMNS)},
                   r.edge_effect_warning
            FROM run_results r
            LEFT JOIN data_features f ON f.data_version_id = :dv AND f.layer = 'spatial_units'
                 AND f.feature_id = r.unit_id
            WHERE r.run_id = :run
              AND (CAST(:g AS text) IS NULL OR r.group_id = :g)
              AND (CAST(:s AS text) IS NULL OR r.service_id = :s)
              AND (CAST(:i AS text) IS NULL OR r.indicator = :i)
            ORDER BY r.unit_id, r.group_id, r.service_id, r.indicator
            """
        ),
        {"run": run.id, "dv": run.data_version_id, "g": group, "s": service, "i": indicator},
    ).mappings()
    return stored_rows([dict(r) for r in rows], run.indicators, run.diagnostics)


def _results_with_baseline(
    db: Session,
    run: Run,
    group: str | None = None,
    service: str | None = None,
    indicator: str | None = None,
) -> list[ResultRow]:
    """The rows of ``run`` with the values without the scenario, as its screens show them (#356).

    A run computes both situations and stores them (ADR 0017, "Differences"; #43). A Paper 1 run
    made before that computed one: its values without the scenario come from the baseline run of
    :func:`compare_runs`, with the difference of the medians; without one they stay empty.
    """
    rows = _results(db, run, group, service, indicator)
    if run.is_baseline or run.model_id != BASELINE_MODEL_ID or gives_own_effect(run.diagnostics):
        return rows
    baseline = _baseline_run(db, run)
    if baseline is None:
        return rows
    without = {
        (r.unit_id, r.group_id, r.service_id, r.indicator): r
        for r in _results(db, baseline, group, service, indicator)
    }
    filled = []
    for r in rows:
        b = without.get((r.unit_id, r.group_id, r.service_id, r.indicator))
        if b is not None:
            r = r.model_copy(
                update={
                    "baseline": b.median,
                    "baseline_low": b.low,
                    "baseline_high": b.high,
                    **difference_fields("medians", r.median, b.median),
                }
            )
        filled.append(r)
    return filled


@router.get("/{run_id}/results", response_model=list[ResultRow])
def run_results(
    run_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    group: Annotated[str | None, Query()] = None,
    service: Annotated[str | None, Query()] = None,
    indicator: Annotated[str | None, Query()] = None,
) -> list[ResultRow]:
    """Summary values per ``unit × group × service × time`` (core units only).

    A scenario run also gives the value without the scenario, computed in the same run on the
    same draws, and the median and interval of the draw-by-draw differences (``difference_kind``
    ``draws``; ADR 0017). A Paper 1 run made before 0.16.0 takes them from the baseline run of
    ``GET /runs/{id}/compare``, with the difference of the medians, or leaves them empty.
    """
    run = get_visible_run(db, run_id, user)
    _require_succeeded(db, run)
    return _results_with_baseline(db, run, group, service, indicator)


@router.get(
    "/{run_id}/totals",
    response_model=list[TotalRow],
    responses={409: {"description": "The run has not succeeded, or has no stored totals"}},
)
def run_totals(
    run_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    group: Annotated[str | None, Query()] = None,
    service: Annotated[str | None, Query()] = None,
    indicator: Annotated[str | None, Query()] = None,
) -> list[TotalRow]:
    """Municipality totals per service (and group) of the additive indicators (Spec 01 §4.5).

    Computed by the worker, draw by draw over the core units (ADR 0017 ``summarise_total``), and
    stored with the run, so they stay available after its samples are deleted. Only indicators
    in service units per period are added (``additive``); shares and coverages have no total.
    A run made before totals were stored answers 409. A scenario run also gives each total
    without the scenario and the difference, taken in each draw (#43).
    """
    run = get_visible_run(db, run_id, user)
    _require_succeeded(db, run)
    rows = db.scalar(
        text("SELECT rows FROM run_tables WHERE run_id = :r AND table_name = :n"),
        {"r": run.id, "n": TOTALS_TABLE},
    )
    if rows is None:
        if any(_indicator(run.model_id, i).additive for i in run.indicators or []):
            raise HTTPException(status.HTTP_409_CONFLICT, msg("error.no_totals"))
        return []  # no additive indicator, so no total (for example the diagnostic model)
    return [
        TotalRow(**row, difference_kind=None if row.get("difference") is None else "draws")
        for row in rows
        if (group is None or row["group_id"] == group)
        and (service is None or row["service_id"] == service)
        and (indicator is None or row["indicator"] == indicator)
    ]


@router.get("/{run_id}/summary", response_model=ResultSummaryOut)
def run_summary(
    run_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    group: Annotated[str, Query()],
    service: Annotated[str, Query()],
    indicator: Annotated[str, Query()],
) -> ResultSummaryOut:
    """Which core units change with the scenario, for one indicator, group and service.

    A unit changes when its difference is not 0 in at least one draw (ADR 0017); in a run without
    draw-by-draw differences, when its median differs from the value without the scenario. Units
    without a value without the scenario are counted apart (``without_baseline``).
    """
    run = get_visible_run(db, run_id, user)
    _require_succeeded(db, run)
    rows = _results_with_baseline(db, run, group, service, indicator)
    changed = sorted(
        (
            ChangedUnitOut(
                unit_id=r.unit_id,
                unit_name=r.unit_name,
                before=r.baseline,
                before_low=r.baseline_low,
                before_high=r.baseline_high,
                after=r.median,
                after_low=r.low,
                after_high=r.high,
                difference=r.difference,
                difference_low=r.difference_low,
                difference_high=r.difference_high,
                difference_kind=r.difference_kind,
                changed_share=r.changed_share,
            )
            for r in rows
            if r.changed
            and r.difference is not None
            and r.baseline is not None
            and r.median is not None
        ),
        key=lambda c: (-abs(c.difference), -(c.changed_share or 0), c.unit_id),
    )
    without = sum(1 for r in rows if r.difference is None)
    return ResultSummaryOut(
        indicator=indicator,
        group_id=group,
        service_id=service,
        units=len(rows),
        changed=changed,
        unchanged=len(rows) - len(changed) - without,
        without_baseline=without,
    )


@router.get("/{run_id}/tables/{name}")
def run_table(
    run_id: uuid.UUID,
    name: Literal[
        "travel_times",
        "unit_changes",
        "capacity",
        "facility_coverage",
        "nearest_facility",
        "coverage_categories",
        "change_causes",
        "effect_shares",
        "effect_facilities",
        "gap_explanations",
        "gap_statements",
        "gap_what_if",
        "bbn_cpts",
        "bbn_explanations",
        "edge_effect_test",
        "origin_gaps",
    ],
    user: CurrentUser,
    db: Db,
) -> list[dict[str, object]]:
    """Model tables of a run.

    ``travel_times`` (before/after, hand-check) and ``unit_changes`` of the diagnostic model;
    ``capacity``, ``facility_coverage``, ``nearest_facility`` and ``coverage_categories`` of
    ``paper1-service-gap`` (Spec 01 R14, R15–R18; OQ-46); ``change_causes`` of its scenario runs
    (why the supply changes: the trip, hours per person and each new facility, Spec 01 §8.4;
    OQ-60), and ``effect_shares`` (per core unit, the share of draws in each gap state and coverage
    category with and without the scenario, and their difference) and ``effect_facilities`` (the
    coverage of each facility without the scenario and the draw-by-draw differences; ADR 0017,
    #43); ``gap_explanations`` (per core unit and gap state, how often each cause is in each
    state in the unit's draws and in the draws of all core units) and ``gap_statements`` (per core
    unit and cause, whether it is a standing difficulty and whether a high gap depends on it, with
    the measures; Spec 01 §4.4, R26; OQ-50); ``gap_what_if`` (for the whole area, how likely each
    gap state would be if only one cause were set: a guide to which scenario to try, never a
    result; OQ-61); ``bbn_cpts`` and ``bbn_explanations`` only of runs
    before ``paper1-service-gap`` 0.13.0, which learned a network (OQ-4, amended 2026-12-26);
    ``edge_effect_test`` (the current
    situation again with 3/4 of the buffer limit, per service; Spec 01 R3a; OQ-28 decision 3);
    ``origin_gaps`` (per origin of a unit with several: its gap and its share of the unit's gap,
    and whether that share is disproportionate; Spec 01 R13a; OQ-51).
    """
    run = get_visible_run(db, run_id, user)
    _require_succeeded(db, run)
    rows = db.scalar(
        text("SELECT rows FROM run_tables WHERE run_id = :r AND table_name = :n"),
        {"r": run.id, "n": name},
    )
    return list(rows or [])


def _route_out(route: NearestRoute | None) -> NearestRouteOut | None:
    if route is None:
        return None
    return NearestRouteOut(
        facility_id=str(route.facility_id),
        facility_name=route.facility_name,
        travel_time_min=route.travel_time_min,
        edge_ids=list(route.edge_ids),
    )


@router.get("/{run_id}/routes", response_model=UnitRoutesOut)
def run_routes(
    run_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    service: Annotated[str, Query(min_length=1, max_length=64)],
    mode: Literal["walk", "car"],
) -> UnitRoutesOut:
    """Per core unit, the nearest facility offering ``service`` and the quickest route by ``mode``.

    With and without the run's scenario, on the run's network, closures and facilities, so the
    minutes equal the run's travel times (#254). Computed on request; nothing is stored.
    """
    run = get_visible_run(db, run_id, user)
    _require_succeeded(db, run)
    try:
        routes = unit_routes(db, run, service, TransportMode(mode))
    except UnknownRouteServiceError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, msg("route.unknown_service", service=service)
        ) from None
    return UnitRoutesOut(
        run_id=run.id,
        service_id=service,
        mode=mode,
        units=[
            UnitRouteOut(
                unit_id=str(r.unit_id),
                baseline=_route_out(r.baseline),
                scenario=_route_out(r.scenario),
            )
            for r in routes
        ],
    )


@router.get(
    "/{run_id}/compare",
    response_model=CompareOut,
    responses={409: {"description": "Runs on different data versions of different scenarios"}},
)
def compare_runs(
    run_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    other: Annotated[uuid.UUID | None, Query(alias="with")] = None,
) -> CompareOut:
    """Compare a run with the baseline run of its data version, or with another run.

    Only runs of the same model are compared: the baseline is the latest succeeded baseline run
    of the run's model with the same settings, or else the latest one (#72, #43).

    When only the scenarios of the two runs differ, the difference is taken in each draw: its
    median and interval. Otherwise it is the difference of the two medians, without an interval,
    and ``not_paired`` names why (ADR 0017, "Differences").

    Runs with different forms of the access weight are compared only for the same scenario with
    the same content on the same data version (OQ-43). ``other_differences`` names what else
    differs, such as the parameter set or the seed; the difference shows the form alone only when
    it is empty.

    Runs on different data versions are compared only if they belong to the same scenario; the
    result is then labelled as a cross-data-version comparison.
    """
    a = get_visible_run(db, run_id, user)
    _require_succeeded(db, a)
    if other is None:
        b = _baseline_run(db, a)
        if b is None and not a.is_baseline and weight_form(a) == "cutoff":
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                msg("error.no_baseline_cutoff", version=a.package_version),
            )
        if b is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                msg("error.no_baseline_model", model=a.model_id, version=a.package_version),
            )
    else:
        b = get_visible_run(db, other, user)
        _require_succeeded(db, b)
    if a.model_id != b.model_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, msg("error.compare_models", a=a.model_id, b=b.model_id)
        )
    cross = a.data_version_id != b.data_version_id
    if cross and a.scenario_id != b.scenario_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            msg("error.compare_data_versions", a=a.package_version, b=b.package_version),
        )
    if weight_form(a) != weight_form(b) and (
        cross or a.scenario_id != b.scenario_id or not same_content(db, a, b)
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, msg("error.compare_weight_forms"))
    results_a, results_b = _results(db, a), _results(db, b)
    drawn = run_differences(db, a, b, results_a, results_b)
    rows_b = {cell_key(r): r for r in results_b}
    exact = {i["id"] for i in a.indicators or [] if i["deterministic"]}
    rows = []
    for r in results_a:
        o = rows_b.get(cell_key(r))
        d = drawn.by_cell.get(cell_key(r))
        kind = _difference_kind(r.indicator in exact, paired=not drawn.not_paired)
        rows.append(
            CompareRow(
                unit_id=r.unit_id,
                unit_name=r.unit_name,
                group_id=r.group_id,
                service_id=r.service_id,
                indicator=r.indicator,
                a=IntervalOut(mean=r.mean, median=r.median, low=r.low, high=r.high),
                b=IntervalOut(
                    mean=o.mean if o else None,
                    median=o.median if o else None,
                    low=o.low if o else None,
                    high=o.high if o else None,
                ),
                **difference_fields(
                    kind,
                    r.median,
                    o.median if o else None,
                    None
                    if d is None
                    else {
                        "difference": d.median,
                        "difference_low": d.low,
                        "difference_high": d.high,
                        "changed_share": d.changed_share,
                    },
                ),
                edge_effect_warning=r.edge_effect_warning or bool(o and o.edge_effect_warning),
            )
        )
    label = (
        msg("compare.cross_versions", b=b.package_version, a=a.package_version)
        if cross
        else msg("compare.same_version", version=a.package_version)
    )
    return CompareOut(
        run_a=run_out(db, a, user),
        run_b=run_out(db, b, user),
        cross_data_version=cross,
        label=label,
        other_differences=other_differences(a, b),
        not_paired=drawn.not_paired,
        rows=rows,
    )


@router.get(
    "/{run_id}/export",
    response_class=Response,
    responses={
        200: {"content": {"application/zip": {}}, "description": "Zip archive"},
        409: {"description": "The run's samples file is missing or does not match its SHA-256"},
    },
)
def export_run(
    run_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    format: Annotated[Literal["csv", "gpkg"], Query()] = "csv",
    samples: Annotated[bool, Query(description="Add the per-sample file samples.parquet")] = False,
) -> Response:
    """Export results as CSV or GeoPackage in a zip, with ``metadata.json`` (reproducibility).

    The run's samples file, when it exists, is verified against its recorded SHA-256 first (409
    if it differs). Summaries are exported also after the samples were deleted by the retention
    check (ADR 0017); ``samples=true`` then answers 409 until they are recomputed.
    """
    run = get_visible_run(db, run_id, user)
    _require_succeeded(db, run)
    state = samples_state(db, run)
    if samples and state != "available":
        detail = (
            msg("error.samples_none")
            if state == "none"
            else msg("error.samples_deleted", days=f"{get_settings().samples_retention_days:g}")
        )
        raise HTTPException(status.HTTP_409_CONFLICT, detail)
    inputs = inputs_path(run.samples_path) if run.samples_path and run.inputs_sha256 else None
    if state == "available" and run.samples_path:
        try:
            verify_samples(run.samples_path, run.samples_sha256, str(run.id))
            if inputs is not None:  # the input draws are checked like the samples (#75)
                verify_samples(inputs, run.inputs_sha256, str(run.id))
        except SamplesIntegrityError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    meta = run_out(db, run, user).model_dump(
        mode="json", exclude={"can_cancel", "reused", "reused_for_version"}
    )
    if run.parameter_set_version:
        # The effective rows, so the run can be reproduced without this database (ADR 0021).
        dv = db.get(DataVersion, run.data_version_id)
        assert dv is not None
        effective = effective_set(db, dv, run.parameter_override_set or 0)
        meta["parameter_set"] = {"values": effective.values, "services": effective.services}
    rows = [r.model_dump() for r in _results(db, run)]
    data = export_csv(db, run, meta, rows) if format == "csv" else export_gpkg(db, run, meta, rows)
    if samples and run.samples_path:
        data = with_samples(data, run.samples_path, inputs)
    filename = f"run-{run.id}-{format}.zip"
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/{run_id}/samples/recompute",
    response_model=RunOut,
    responses={409: {"description": "The run never had samples"}},
)
def recompute_samples(run_id: uuid.UUID, user: CurrentUser, db: Db) -> RunOut:
    """Recompute a run's deleted samples into the same run (ADR 0017, "Retention of samples").

    Anyone who can see the run may ask, viewers included. It queues a background job, or joins
    the one already queued; when the samples exist, nothing happens. The run comes back with
    ``samples_state`` ``recomputing`` until the job ends.
    """
    run = get_visible_run(db, run_id, user)
    _require_succeeded(db, run)
    if samples_state(db, run) == "none":
        raise HTTPException(status.HTTP_409_CONFLICT, msg("error.samples_none"))
    request_recompute(db, run, user.id)
    db.commit()
    return run_out(db, run, user)


@router.put("/{run_id}/samples/keep", response_model=RunOut)
def keep_samples(
    run_id: uuid.UUID,
    body: KeepIn,
    user: Annotated[Principal, Depends(require_role("admin"))],
    db: Db,
) -> RunOut:
    """Keep a run's samples (never deleted by the retention check) or not; administrators only."""
    run = get_visible_run(db, run_id, user)
    run.samples_keep = body.keep
    db.commit()
    return run_out(db, run, user)
