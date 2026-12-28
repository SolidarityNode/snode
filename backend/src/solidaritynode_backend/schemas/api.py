"""Request and response models of the HTTP API (the frontend types are generated from them)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from solidaritynode_backend.schemas.scenario import ScenarioBody

__all__ = [
    "AppConfigOut",
    "CatalogOut",
    "CompareOut",
    "CompareRow",
    "CoverageOut",
    "DataVersionOut",
    "ImportIn",
    "ImportOut",
    "IndicatorOut",
    "PreviewIn",
    "PreviewOut",
    "ProfilePatch",
    "ResultRow",
    "RunConfigIn",
    "RunIn",
    "RunOut",
    "ScenarioIn",
    "ScenarioListItem",
    "ScenarioOut",
    "ScenarioPreviewIn",
    "ScenarioPreviewOut",
    "ScenarioVersionOut",
    "SignInCodeIn",
    "SignInLinkIn",
    "SignInRequestIn",
    "SignInSentOut",
    "UserIn",
    "UserOut",
    "UserPatch",
    "ValidationIssue",
    "ValidationOut",
]

Role = Literal["admin", "analyst", "viewer"]
Visibility = Literal["private", "shared"]
RunStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- auth and users ---


Language = Literal["en", "el"]


class SignInRequestIn(_In):
    """Ask for a sign-in email (ADR 0023)."""

    email: str = Field(min_length=3, max_length=254)
    language: Language | None = Field(
        default=None, description="Language of the email if the user has none set"
    )


class SignInSentOut(BaseModel):
    """The same answer whether or not the address is registered."""

    detail: str
    minutes: int
    resend_seconds: int = Field(
        description="Seconds before asking again can send a new e-mail (the UI waits as long)"
    )


class SignInCodeIn(_In):
    """Sign in with the 6-digit code of the email."""

    email: str = Field(min_length=3, max_length=254)
    code: str = Field(pattern=r"^\s*\d{6}\s*$")


class SignInLinkIn(_In):
    """Sign in with the token of the email's link (the part after ``#``)."""

    token: str = Field(min_length=20, max_length=128)


class UserOut(BaseModel):
    """A user account."""

    id: int
    name: str
    email: str | None
    role: Role
    active: bool = Field(description="False while an administrator has blocked the user")
    language: Language | None


class UserIn(_In):
    """New user; a welcome email with a sign-in link and code is sent."""

    email: str = Field(min_length=3, max_length=254)
    name: str = Field(min_length=1, max_length=100)
    role: Role
    language: Language | None = None


class UserPatch(_In):
    """An administrator changes a user's role, status (block), address, name or language."""

    role: Role | None = None
    active: bool | None = None
    email: str | None = Field(default=None, min_length=3, max_length=254)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    language: Language | None = None


class ProfilePatch(_In):
    """A user changes their own name or language."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    language: Language | None = None


class AppConfigOut(BaseModel):
    """Public configuration the frontend needs before login."""

    deployment_mode: Literal["municipality", "hub"]
    basemap: Literal["osm", "blank"]
    app_env: str
    version: str
    git_commit: str
    diagnostic_label: str
    model_id: str = Field(
        description="Model of new runs of the current situation (a scenario without changes) on "
        "data with a parameter set (for example paper1-service-gap)"
    )
    model_version: str = Field(description="Version of that model")
    model_diagnostic: bool = Field(
        description="True when that model only checks the platform: its results are not research "
        "results"
    )
    scenario_model_id: str = Field(
        default="diagnostic-v0",
        description="Model of new runs of scenarios that change something (#72); the same as "
        "model_id since #78, on packages with a parameter set",
    )
    scenario_model_version: str = Field(default="", description="Version of that model")
    scenario_model_diagnostic: bool = Field(
        default=True, description="True when that model only checks the platform"
    )
    docs_url: str = Field(
        description="User guide matching the running version (SOLIDARITYNODE_DOCS_BASE_URL + "
        "major.minor, or dev in development)"
    )


# --- data versions and packages ---


class CoverageOut(BaseModel):
    """Status of one layer for one municipality."""

    municipality_id: str
    layer: str
    status: Literal["missing", "open_data", "estimated", "verified_by_municipality"]
    layer_version: str


class LayerLicenceOut(BaseModel):
    """Licence and attribution of one layer of a data package (ADR 0013)."""

    layer: str
    licence: str
    attribution: str


class DataVersionOut(BaseModel):
    """An imported data package version."""

    id: int
    package_id: str
    version: str
    schema_version: str
    created: date
    active: bool
    imported_at: datetime
    synthetic: bool
    study_area: dict[str, Any]
    changelog: list[dict[str, Any]]
    processing_notes: list[str]
    sources: list[dict[str, Any]]
    layer_licences: list[LayerLicenceOut] = Field(
        default_factory=list, description="Licence and attribution per layer (schema 2.0)"
    )
    coverage: list[CoverageOut]
    edge_effect_units: list[str]


class GroupOut(BaseModel):
    """A population group of a data version (never a measure of need; OQ-6)."""

    group_id: str
    name: str
    definition_rule: str


class ServiceOut(BaseModel):
    """A service of a data version with its service unit (OQ-24)."""

    service_id: str
    name: str
    service_unit: str
    max_acceptable_wait: str | None = None


class CatalogOut(BaseModel):
    """Groups and services of a data version."""

    groups: list[GroupOut]
    services: list[ServiceOut]


class TransitStopOut(BaseModel):
    """A public transport stop of a line."""

    stop_id: str
    name: str


class TransitLineOut(BaseModel):
    """A public transport line of a data version (GTFS route; schema 2.1, #64)."""

    route_id: str
    short_name: str
    long_name: str
    days: list[str] = Field(description="Days with at least one trip: mo, tu, we, th, fr, sa, su")
    trips_per_week: int = Field(description="Trips in a week in which the calendar runs")
    stops: list[TransitStopOut] = Field(description="Stops in order, along the outward direction")


class AvailablePackage(BaseModel):
    """A package offered for import from the server's package directory."""

    name: str
    package_id: str | None
    version: str | None
    created: str | None


class PreviewIn(_In):
    """Preview a package available on the server."""

    name: str


class FieldChange(BaseModel):
    """A feature whose attributes or geometry changed."""

    id: str
    fields: list[str]


class LayerDiff(BaseModel):
    """Changes in one layer against the active version."""

    added: list[str]
    changed: list[FieldChange]
    closed: list[str]
    removed: list[str]
    unchanged: int
    total: int


class CoverageChange(BaseModel):
    """A coverage status that changes."""

    municipality_id: str
    layer: str
    before: str | None
    after: str


class ParameterSetPreview(BaseModel):
    """Counts of the parameter set layer of a package (ADR 0021, schema 2.1)."""

    values: int
    """Rows of ``parameters/values.csv``: one uncertain parameter each."""
    services: int
    """Rows of ``parameters/services.csv``: one service configuration each."""
    per_parameter: dict[str, int]
    """Rows per parameter code, in the order of the ADR 0021 parameter table."""
    placeholders: int
    """Rows whose note says ``placeholder``."""


class PreviewOut(BaseModel):
    """Preview of a package import; nothing has been written yet."""

    staging_id: str | None = None
    source: str
    package_id: str
    version: str
    schema_version: str
    created: str
    synthetic: bool
    changelog: list[dict[str, Any]]
    active: dict[str, str] | None
    status: Literal["new", "update", "same_version", "conflict", "other_package"]
    layers: dict[str, LayerDiff]
    coverage_changes: list[CoverageChange]
    parameter_set: ParameterSetPreview | None = None
    """The package's parameter set, or ``None`` when it has none."""
    problems: list[str]
    warnings: list[str]


class ImportIn(_In):
    """Confirm an import previewed before: either a server package name or a staging id."""

    name: str | None = None
    staging_id: str | None = None
    confirm_package_id: str | None = None
    """Required when the package is for another study area than the active data."""


class RevalidationOut(BaseModel):
    """A scenario whose references do not resolve against a data version."""

    scenario_id: str
    name: str
    problems: list[str]


class ImportOut(BaseModel):
    """Outcome of an import."""

    data_version_id: int
    noop: bool
    baseline_run_id: str | None
    revalidation: list[RevalidationOut]


# --- scenarios ---


class ScenarioIn(_In):
    """Create a scenario, or save a new version of it."""

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    visibility: Visibility = "private"
    body: ScenarioBody = Field(default_factory=ScenarioBody)


class DataVersionRef(BaseModel):
    """Short reference to a data version."""

    id: int
    package_id: str
    version: str
    active: bool


class RunSummary(BaseModel):
    """Status of one run of a scenario (an existing run: its id can always be opened)."""

    id: uuid.UUID
    status: RunStatus
    progress: float
    data_version_id: int
    package_version: str
    created_at: datetime


class ScenarioListItem(BaseModel):
    """A scenario in the list."""

    id: uuid.UUID
    name: str
    description: str
    visibility: Visibility
    owner: str | None
    owner_id: int | None
    is_baseline: bool
    latest_version: int
    data_version: DataVersionRef
    updated_at: datetime
    latest_run: RunSummary | None = Field(
        description="Newest run on the active data version; null if there is none"
    )
    latest_run_other_data: RunSummary | None = Field(
        description="Newest run on any other data version, only when there is no run on the "
        "active one (the list then says 'Latest run on data X')"
    )
    problems: list[str]
    can_edit: bool


class ScenarioVersionOut(BaseModel):
    """One immutable version of a scenario."""

    scenario_id: uuid.UUID
    version: int
    name: str
    description: str
    schema_version: str
    body: ScenarioBody
    data_version: DataVersionRef
    created_at: datetime
    created_by: str | None


class ScenarioOut(ScenarioListItem):
    """A scenario with its latest version and the list of versions."""

    current: ScenarioVersionOut
    versions: list[int]
    created_at: datetime


class ValidationIssue(BaseModel):
    """One validation error."""

    loc: list[str]
    msg: str


class ValidationOut(BaseModel):
    """Result of validating a scenario without saving it."""

    valid: bool
    errors: list[ValidationIssue]
    problems: list[str]


# --- runs ---

WeightForm = Literal["gaussian", "cutoff"]
"""Form of the access weight a Paper 1 run used (Spec 01 R9, R10; OQ-3)."""


class RunConfigIn(_In):
    """Run configuration (recorded on the run and part of its input hash)."""

    n_samples: int | None = Field(default=None, ge=1, le=10_000)
    step_delay_s: float | None = Field(default=None, ge=0, le=60)
    w_form: WeightForm | None = Field(
        default=None,
        description="Form of the access weight of the Paper 1 model (Spec 01 R9, R10; OQ-3): "
        "gaussian (default) or cutoff, the plain cut-off, for sensitivity analysis only",
    )


class RunIn(_In):
    """Start a run."""

    scenario_id: uuid.UUID
    scenario_version: int | None = None
    data_version_id: int | None = None
    seed: int | None = Field(
        default=None,
        ge=0,
        le=2**31 - 1,
        description="Random seed; when omitted one is drawn and recorded (seed_source: drawn)",
    )
    config: RunConfigIn = Field(default_factory=RunConfigIn)
    force: bool = False


class IndicatorOut(BaseModel):
    """Description of an output indicator."""

    id: str
    label: str
    unit: str
    deterministic: bool
    group_dependent: bool
    better: Literal["lower", "higher"] | None = Field(
        default=None,
        description="Which direction is better for the people concerned (lower, higher) or "
        "null; screens use it to say whether a change is better or worse",
    )
    additive: bool = Field(
        default=False,
        description="Values of different spatial units may be added (a quantity per service and "
        "week); only these indicators have municipality totals (GET /runs/{id}/totals)",
    )


class BufferWarningOut(BaseModel):
    """A ``T₀`` of the run can exceed the package's buffer time limit (Spec 01 R2; OQ-28)."""

    code: Literal["buffer_limit_exceeded"] = "buffer_limit_exceeded"
    limit_min: float = Field(description="Buffer time limit of the package (manifest), minutes")
    t0_max_min: float | None = Field(
        description="Largest walking or car T0 the parameter set can draw, minutes; null when a "
        "row has no upper bound (lognormal)"
    )


class RunOut(BaseModel):
    """A run with every reproducibility field and its lifecycle."""

    id: uuid.UUID
    scenario_id: uuid.UUID
    scenario_version: int
    scenario_name: str
    is_baseline: bool
    data_version_id: int
    package_id: str
    package_version: str
    code_version: str
    model_id: str
    model_version: str
    diagnostic: bool
    seed: int
    config: dict[str, Any]
    input_hash: str
    status: RunStatus
    progress: float
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    created_by: str | None
    reused: bool = False
    reused_for_version: int | None = Field(
        default=None,
        description="The scenario version that was asked for, when POST /runs answers with a run "
        "computed for another version (scenario_version) of the same scenario with the same "
        "content; null otherwise",
    )
    indicators: list[IndicatorOut]
    diagnostics: dict[str, Any] | None
    edge_effect_units: list[str]
    can_cancel: bool
    w_form: WeightForm | None = Field(
        default=None,
        description="Form of the access weight (Spec 01 R10): gaussian, the default, "
        "or cutoff, a run for sensitivity analysis only; null for a model "
        "without access weights",
    )
    interval_quantiles: list[float] | None = Field(
        default=None,
        description="Quantile levels of every result's low and high bounds (for example "
        "[0.05, 0.95], a 90 % interval); null for runs recorded before they were stored.",
    )
    samples_sha256: str | None = Field(
        default=None, description="SHA-256 of the samples Parquet file (verified on export)"
    )
    samples_estimate_bytes: int | None = Field(
        default=None,
        description="Estimated samples file size before compression, computed before the run",
    )
    samples_limit_bytes: int | None = Field(
        default=None, description="Warning limit for the samples file in force at creation"
    )
    seed_source: Literal["given", "drawn"] = Field(
        default="given", description="Whether the seed was given or drawn because none was"
    )
    code_version_dirty: bool = Field(
        default=False,
        description="The code version has uncommitted changes (-dirty) or is unknown: the run is "
        "reproducible only on the machine that made it",
    )
    environment: dict[str, str] | None = Field(
        default=None,
        description="Platform (SolidarityNode), Python and NumPy versions and the OS of the worker "
        "(not in the hash)",
    )
    reuse_refused: str | None = Field(
        default=None,
        description="Why a matching earlier run was not reused (its results file failed the "
        "integrity check)",
    )
    all_residents: bool = Field(
        default=False,
        description="The run reports all residents as its own lens, group id ALL, before the "
        "groups (Spec 01 R8, §8.4)",
    )
    inputs_sha256: str | None = Field(
        default=None,
        description="SHA-256 of inputs.parquet, the draws of every uncertain input of the run "
        "(R26); null when the model reports none",
    )
    parameter_set_version: str | None = Field(
        default=None,
        description="Version of the effective parameter set the run drew from (ADR 0021): "
        "<package_id> <package version>+local.<N>; null for models that do not read it",
    )
    buffer_warning: BufferWarningOut | None = Field(
        default=None,
        description="A walking or car T0 can exceed the buffer time limit of the package, so the "
        "buffer may be too small (OQ-28); null otherwise or for models that do not read T0",
    )
    travel_times_run_id: uuid.UUID | None = Field(
        default=None,
        description="The diagnostic-v0 run of the same scenario and data, whose travel times to "
        "the nearest facility (without traffic and parking) explain this run's result (#78)",
    )
    parameter_set_sha256: str | None = Field(
        default=None, description="SHA-256 of the effective parameter set rows (ADR 0021)"
    )
    reference_period: str | None = Field(
        default=None,
        description="Reference period of the run's quantities (ISO 8601 duration, P1W = one "
        "week; Spec 01 R4); null for models without one",
    )
    unit_type: Literal["postal_code", "local_community", "spatial_unit"] = Field(
        default="spatial_unit",
        description="What the spatial units of the run's data are (data package manifest "
        "spatial_unit_type): postal_code (ΤΚ, #201), local_community (packages made before "
        "#201) or a generic spatial unit",
    )
    samples_state: Literal["none", "available", "deleted", "recomputing"] = Field(
        default="none",
        description="Whether the per-sample file can be used now: none (no samples), available, "
        "deleted after the retention period, or recomputing (ADR 0017)",
    )
    samples_expires_at: datetime | None = Field(
        default=None,
        description="When the samples file will be deleted; null when kept, deleted or absent",
    )
    samples_deleted_at: datetime | None = None
    samples_keep: bool = Field(
        default=False, description="Set by an administrator: the samples are never deleted"
    )
    samples_retention_days: float = Field(
        default=30, description="Days samples are kept after they are written or recomputed"
    )


DifferenceKind = Literal["draws", "medians", "exact"]
"""How a difference was taken (ADR 0017, "Differences"; #43)."""


class TotalRow(BaseModel):
    """Municipality total of one additive indicator for ``group × service × time`` (#82).

    Draw ``i`` of the total is the sum of draw ``i`` over the core units of the study area, so
    ``low`` and ``high`` are the interval of the total, not sums of the units' bounds (Spec 01
    §4.5; ADR 0017). Groups and services are never added together. When a core unit has no
    value for the cell, the total is not computable: the statistics are null and the unit is in
    ``missing_units``.

    A run of a scenario also gives the total without it and the difference, taken between the two
    totals of the same draw (#43); both are null for the current situation and earlier runs.
    """

    indicator: str
    group_id: str
    service_id: str
    time_label: str
    mean: float | None
    median: float | None
    low: float | None
    high: float | None
    baseline: float | None = Field(
        default=None, description="Total without the scenario, on the same draws (median)"
    )
    baseline_low: float | None = Field(
        default=None, description="Lower interval bound of the total without the scenario"
    )
    baseline_high: float | None = Field(
        default=None, description="Upper interval bound of the total without the scenario"
    )
    difference: float | None = Field(
        default=None, description="Median of the draw-by-draw differences of the total"
    )
    difference_low: float | None = Field(
        default=None,
        description="Lower interval bound of the draw-by-draw differences (difference_kind draws)",
    )
    difference_high: float | None = Field(
        default=None, description="Upper interval bound of the draw-by-draw differences"
    )
    difference_kind: DifferenceKind | None = Field(
        default=None,
        description="draws: median and interval of the differences taken in each draw, in general "
        "not the difference of the two medians; medians: the difference of the two medians, "
        "without an interval; exact: the values have no uncertainty; null without a difference",
    )
    changed_share: float | None = Field(
        default=None,
        description="Share of draws, 0 to 1, in which the value changes (difference_kind draws)",
    )
    n_samples: int | None = Field(description="Number of draws; 0 for a deterministic total")
    units: int = Field(description="Number of core units added")
    missing_units: list[str] = Field(description="Core units without a value for this cell")


class ResultRow(BaseModel):
    """Summary statistics of one indicator for ``unit × group × service × time`` (ADR 0017).

    ``median`` is the central value shown on maps and tables; ``low`` and ``high`` are the
    quantiles given by the run's ``interval_quantiles``; ``mean`` is stored and exported.
    """

    unit_id: str
    unit_name: str
    group_id: str
    service_id: str
    time_label: str
    indicator: str
    mean: float | None
    median: float | None
    low: float | None
    high: float | None
    baseline: float | None = Field(
        description="Value without the scenario (median); empty when there is none to compare with"
    )
    baseline_low: float | None = Field(
        default=None, description="Lower interval bound of the value without the scenario"
    )
    baseline_high: float | None = Field(
        default=None, description="Upper interval bound of the value without the scenario"
    )
    difference: float | None = Field(
        default=None,
        description="With the scenario minus without it, where both exist; same unit as the "
        "indicator. difference_kind says how it was taken",
    )
    difference_low: float | None = Field(
        default=None,
        description="Lower interval bound of the draw-by-draw differences (difference_kind draws)",
    )
    difference_high: float | None = Field(
        default=None, description="Upper interval bound of the draw-by-draw differences"
    )
    difference_kind: DifferenceKind | None = Field(
        default=None,
        description="draws: median and interval of the differences taken in each draw, in general "
        "not the difference of the two medians; medians: the difference of the two medians, "
        "without an interval; exact: the values have no uncertainty; null without a difference",
    )
    changed_share: float | None = Field(
        default=None,
        description="Share of draws, 0 to 1, in which the value changes (difference_kind draws)",
    )
    changed: bool = Field(
        default=False,
        description="Whether the value changes with the scenario: in at least one draw when the "
        "difference was taken draw by draw, otherwise when the difference is not 0",
    )
    edge_effect_warning: bool


class ScenarioPreviewIn(_In):
    """Start a preview of scenario changes (ADR 0017); always on the active data version."""

    editor_id: uuid.UUID = Field(
        description="Random id the scenario editor makes when it opens; a new preview with the "
        "same editor id replaces the user's one before"
    )
    body: ScenarioBody = Field(description="The changes on the screen, saved or not")
    seed: int | None = Field(
        default=None,
        ge=0,
        le=2**31 - 1,
        description="Random seed; when omitted one is drawn and returned",
    )
    config: RunConfigIn = Field(default_factory=RunConfigIn)


class ScenarioPreviewOut(BaseModel):
    """A preview: the calculation of a run, for its owner only, and never kept (ADR 0017)."""

    id: uuid.UUID
    status: RunStatus = Field(description="queued means that the preview waits for the worker")
    progress: float
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    data_version_id: int
    package_id: str
    package_version: str
    model_id: str
    model_version: str
    diagnostic: bool
    all_residents: bool = Field(description="Whether the results have the group ALL (R8)")
    seed: int
    n_samples: int = Field(description="Number of draws, the same as in a run")
    w_form: WeightForm | None
    interval_quantiles: list[float]
    parameter_set_version: str | None
    parameter_set_sha256: str | None
    reference_period: str | None
    indicators: list[IndicatorOut]
    diagnostics: dict[str, Any] | None = Field(
        description="As in a run, for example the changes without effect yet (recorded_only)"
    )
    kept_minutes: float = Field(
        description="A preview is deleted when nobody has read it for this long; reading its "
        "status or its results starts the time again"
    )


class ChangedUnitOut(BaseModel):
    """A unit whose value changes with the scenario (see :class:`ResultSummaryOut`)."""

    unit_id: str
    unit_name: str
    before: float
    before_low: float | None
    before_high: float | None
    after: float
    after_low: float | None
    after_high: float | None
    difference: float
    difference_low: float | None = Field(
        default=None,
        description="Lower interval bound of the draw-by-draw differences (difference_kind draws)",
    )
    difference_high: float | None = Field(
        default=None, description="Upper interval bound of the draw-by-draw differences"
    )
    difference_kind: DifferenceKind | None = Field(
        default=None,
        description="draws: median and interval of the differences taken in each draw, in general "
        "not the difference of the two medians; medians: the difference of the two medians, "
        "without an interval; exact: the values have no uncertainty; null without a difference",
    )
    changed_share: float | None = Field(
        default=None,
        description="Share of draws, 0 to 1, in which the value changes (difference_kind draws)",
    )


class NearestRouteOut(BaseModel):
    """The nearest facility offering the service and the quickest route to it (#254)."""

    facility_id: str
    facility_name: str
    #: Minutes, equal to the run's ``travel_time_<mode>_min`` value.
    travel_time_min: float
    #: Network edges of the route, in travel order.
    edge_ids: list[str]


class UnitRouteOut(BaseModel):
    """A unit's nearest facility and route without the scenario and with it.

    ``None`` when no facility offering the service can be reached.
    """

    unit_id: str
    baseline: NearestRouteOut | None
    scenario: NearestRouteOut | None


class UnitRoutesOut(BaseModel):
    """Per core unit, the nearest facility and route of a run, for one service and mode."""

    run_id: uuid.UUID
    service_id: str
    mode: Literal["walk", "car"]
    units: list[UnitRouteOut]


class ResultSummaryOut(BaseModel):
    """What changes with the scenario for one indicator, group and service (core units only).

    ``after`` is the median with the scenario and ``before`` the value without it, each with its
    interval. A unit is changed when its difference is not 0 in at least one draw; without common
    draws, when the difference of the medians is not 0. Units are listed from the largest change
    to the smallest. Screens turn this into a sentence.
    """

    indicator: str
    group_id: str
    service_id: str
    units: int
    changed: list[ChangedUnitOut]
    unchanged: int
    without_baseline: int


class IntervalOut(BaseModel):
    """Summary statistics of one value: mean, median and interval bounds."""

    mean: float | None
    median: float | None
    low: float | None
    high: float | None


class CompareRow(BaseModel):
    """Two runs side by side for one cell."""

    unit_id: str
    unit_name: str
    group_id: str
    service_id: str
    indicator: str
    a: IntervalOut
    b: IntervalOut
    difference: float | None = Field(
        description="A − B, where both have a value; difference_kind says how it was taken"
    )
    difference_low: float | None = Field(
        default=None,
        description="Lower interval bound of the draw-by-draw differences (difference_kind draws)",
    )
    difference_high: float | None = Field(
        default=None, description="Upper interval bound of the draw-by-draw differences"
    )
    difference_kind: DifferenceKind | None = Field(
        default=None,
        description="draws: median and interval of the differences taken in each draw, in general "
        "not the difference of the two medians; medians: the difference of the two medians, "
        "without an interval; exact: the values have no uncertainty; null without a difference",
    )
    changed_share: float | None = Field(
        default=None,
        description="Share of draws, 0 to 1, in which the value changes (difference_kind draws)",
    )
    changed: bool = Field(
        default=False,
        description="Whether A and B differ: in at least one draw, or by their medians",
    )
    edge_effect_warning: bool


RunDifference = Literal["parameter_set", "seed", "n_samples", "model_version", "interval_quantiles"]
"""An input of a run, besides its scenario, data version and weight form, that can differ."""


NotPaired = (
    RunDifference
    | Literal["data_version", "weight_form", "samples_deleted", "samples_damaged", "earlier_run"]
)
"""Why the draws of two runs are not paired, so their difference is that of the medians: an input
that differs, samples that were deleted or fail their check, or a scenario run made before runs
stored their own effect (ADR 0017, "Differences"; #43)."""


class CompareOut(BaseModel):
    """Comparison of run ``a`` (scenario) with run ``b`` (baseline or another run)."""

    run_a: RunOut
    run_b: RunOut
    cross_data_version: bool
    label: str
    other_differences: list[RunDifference] = Field(
        description="What else differs between the runs, besides the scenario, the data version "
        "and the form of the access weight. Two forms are compared by the form alone only when "
        "this is empty (Spec 01 R10; OQ-43)"
    )
    not_paired: list[NotPaired] = Field(
        description="Empty when the difference was taken in each draw of the two runs. Otherwise "
        "the difference is that of the two medians, without an interval, and this names why "
        "(ADR 0017). Indicators without uncertainty have an exact difference either way"
    )
    rows: list[CompareRow]


class RoleFeatureOut(BaseModel):
    """State of a role-specific feature (ADR 0012)."""

    role: Literal["municipality", "hub"]
    feature: str
    implemented: bool
    note: str


class StoredRunOut(BaseModel):
    """A run with a samples file, or whose samples were deleted (admin; ADR 0017)."""

    run_id: uuid.UUID
    scenario_name: str
    package_version: str
    created_at: datetime
    samples_bytes: int | None
    samples_state: Literal["none", "available", "deleted", "recomputing"]
    samples_expires_at: datetime | None
    samples_deleted_at: datetime | None
    samples_keep: bool


class KeepIn(_In):
    """Keep a run's samples (never deleted by the retention check) or not."""

    keep: bool


class StorageOut(BaseModel):
    """Disk usage of the results volume (admin; ADR 0017)."""

    results_dir: str
    runs_with_samples: int
    samples_files: int
    samples_bytes: int
    total_bytes: int | None
    free_bytes: int | None
    retention_days: float = 30
    runs: list[StoredRunOut] = Field(default_factory=list)
