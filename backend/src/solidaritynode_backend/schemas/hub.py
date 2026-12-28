"""API models of the hub (ADR 0012): sources, onboarding, facilities, coverage, publishing."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from solidaritynode_backend.schemas.parameters import ProposalsOut
from solidaritynode_backend.schemas.scenario import SourceLevelIn

__all__ = [
    "ApproveIn",
    "ChangesetOut",
    "ChangesetSummaryOut",
    "CheckOut",
    "CoverageCellOut",
    "CoverageRowOut",
    "EdgeEditIn",
    "EdgeOut",
    "FacilityEditIn",
    "FacilityOut",
    "HistoryEntryOut",
    "JobOut",
    "OnboardingDetailOut",
    "OnboardingEventOut",
    "PackageOut",
    "PendingOut",
    "PublishIn",
    "PublishOut",
    "RecordOut",
    "RejectIn",
    "SourceOut",
    "StartedOut",
    "StatusIn",
    "StudyAreaIn",
    "StudyAreaOut",
]

Quality = Literal["open_data", "estimated", "verified_by_municipality"]
Coverage = Literal["missing", "open_data", "estimated", "verified_by_municipality"]
OnboardingStatus = Literal[
    "not_started", "base_ready", "facilities_in_progress", "in_review", "published"
]


class CheckOut(BaseModel):
    """One check of a processing record or one entry of a validation report.

    ``message`` is an English text from the message catalogue; the UI translates it by
    ``code``.
    """

    code: str
    severity: Literal["error", "warning", "info"]
    message: str
    params: dict[str, Any] = Field(default_factory=dict)


class SourceOut(BaseModel):
    """A registered raw source (nothing is processed at registration)."""

    id: int
    name: str
    layer_type: str
    coverage: str
    version: str
    licence: str
    attribution: str
    processing_note: str
    quality: Quality
    synthetic: bool
    file_name: str
    sha256: str
    bytes: int
    details: dict[str, Any]
    registered_at: datetime
    checks: list[CheckOut] = Field(
        default_factory=list, description="What an accepted source lacks (warnings)"
    )
    created: bool = Field(
        default=True, description="False when the same name, version and content existed"
    )


class JobOut(BaseModel):
    """A background job of the hub (base step or package assembly)."""

    id: str
    kind: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    progress: float
    error: str | None
    cancel_requested: bool


class RecordOut(BaseModel):
    """A processing record: inputs with versions and checksums, parameters, outputs, checks."""

    id: int
    kind: str
    municipality_id: str | None
    study_area_id: str | None
    status: Literal["running", "succeeded", "failed"]
    processing_note: str
    inputs: list[dict[str, Any]]
    parameters: dict[str, Any]
    outputs: dict[str, Any]
    checks: list[CheckOut]
    affected_municipalities: list[str]
    changed: bool
    summary: str
    created_at: datetime
    finished_at: datetime | None
    created_by_name: str | None = None
    job: JobOut | None = None


class OnboardingEventOut(BaseModel):
    """A status transition: from, to, who and when."""

    from_status: OnboardingStatus | None
    to_status: OnboardingStatus
    by: str | None
    at: datetime
    note: str


class CoverageCellOut(BaseModel):
    """Status of one layer of one municipality."""

    status: Coverage
    version: str
    updated_at: datetime | None


class CoverageRowOut(BaseModel):
    """One municipality of the coverage matrix (and of the onboarding list)."""

    municipality_id: str
    name: str
    status: OnboardingStatus
    onboarded: bool
    layers: dict[str, CoverageCellOut]


class OnboardingDetailOut(BaseModel):
    """One municipality: status, history, base-step reports, facilities and changesets."""

    municipality_id: str
    name: str
    status: OnboardingStatus
    layers: dict[str, CoverageCellOut]
    events: list[OnboardingEventOut]
    records: list[RecordOut]
    job: JobOut | None
    facilities_open: int
    facilities_closed: int


class StartedOut(BaseModel):
    """A queued job and its processing record."""

    record_id: int
    job_id: str


class StatusIn(BaseModel):
    """A status chosen by a person (for example ready for review)."""

    status: OnboardingStatus


class FacilityOut(BaseModel):
    """A curated facility (open or closed)."""

    facility_id: str
    municipality_id: str
    properties: dict[str, Any]
    quality: Quality
    valid_from: date
    valid_to: date | None
    x: float
    y: float


class EdgeOut(BaseModel):
    """An open network edge with the attributes a correction may change (ADR 0024)."""

    edge_id: str
    municipality_id: str
    quality: Quality
    from_node_id: str
    to_node_id: str
    length_m: float | None
    steps: bool
    travel_time_walk_min: float | None = Field(
        description="Minutes as drawn (from → to); null: not passable that way"
    )
    travel_time_walk_tf_min: float | None = Field(
        description="Minutes against the drawing (to → from); null: not passable that way"
    )
    travel_time_car_min: float | None
    travel_time_car_tf_min: float | None
    closable: bool = Field(description="Whether a scenario may close it")
    corrected_fields: list[str] = Field(
        description="Fields whose value is a correction of the hub, not the source's"
    )
    geometry: dict[str, Any] = Field(description="GeoJSON geometry, EPSG:4326")


class EdgeModeIn(BaseModel):
    """How one mode uses an edge; an open direction needs minutes above 0."""

    model_config = ConfigDict(extra="forbid")

    direction: Literal["both", "forward", "backward", "none"] = Field(
        description="forward: one-way as drawn (from → to); backward: one-way against the "
        "drawing (to → from); none: not usable by this mode"
    )
    from_to_min: float | None = None
    to_from_min: float | None = None


class EdgeEditIn(BaseModel):
    """A correction of one network edge; what is left out keeps its value."""

    model_config = ConfigDict(extra="forbid")

    edge_id: str
    modes: dict[Literal["walk", "car"], EdgeModeIn] = Field(default_factory=dict)
    closable: bool | None = None
    comment: str = ""


class ChangesetItemOut(BaseModel):
    """One change: a facility added, updated (with the changed fields) or closed, or an edge."""

    item_no: int
    action: Literal["add", "update", "close"]
    facility_id: str | None
    edge_id: str | None = Field(default=None, description="Of a correction of a network edge")
    label: str
    rows: list[int]
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    fields: list[str]
    conflict: dict[str, Any] | None = Field(
        default=None,
        description="Municipal submissions: the facility changed in the hub since the "
        "municipality's package (fields, municipality's, hub's and proposed values)",
    )
    resolution: Literal["municipality", "hub"] | None = None


class ChangesetSummaryOut(BaseModel):
    """A changeset in a list."""

    id: int
    kind: Literal["import", "manual", "submission", "edge"]
    municipality_id: str
    municipality_name: str | None = None
    """Shown with the code, for example ``M-A · Municipality A`` (UAT 02, A11)."""
    status: Literal["pending", "approved", "rejected", "withdrawn"]
    source: str
    comment: str
    file_name: str | None
    complete_list: bool
    is_correction: bool
    created_at: datetime
    decided_at: datetime | None
    created_by_name: str | None
    decided_by_name: str | None
    summary: dict[str, int] | None
    errors: int | None


class ChangesetOut(ChangesetSummaryOut):
    """A changeset with its validation report and items (the preview)."""

    licence: str
    attribution: str
    file_sha256: str | None
    decision_comment: str
    record_id: int | None
    report: dict[str, Any]
    items: list[ChangesetItemOut]
    installation_id: uuid.UUID | None = None
    submission_uuid: uuid.UUID | None = None
    submitted_by: str | None = None
    submitter_role: str | None = None
    base_package_version: str | None = None
    offline: bool = False
    review_started_at: datetime | None = None
    review_started_by_name: str | None = None
    network_check: RecordOut | None = Field(
        default=None,
        description="The connectivity check after an approved correction of an edge (ADR 0024)",
    )


class ApproveIn(BaseModel):
    """Approval of a changeset; a complete-list import repeats how many facilities close."""

    comment: str = ""
    confirm_close: int | None = Field(
        default=None, description="Number of facilities that will be closed (complete list)"
    )
    resolutions: dict[int, Literal["municipality", "hub"]] = Field(
        default_factory=dict,
        description="Per conflicting item number: apply the municipality's change or keep the "
        "hub's value (ADR 0014 A8)",
    )


class RejectIn(BaseModel):
    """Rejection of a changeset."""

    comment: str = ""


class ServiceInputs(BaseModel):
    """Capacity inputs of one service of a facility."""

    service_id: str
    places: float | None = None
    staff: float | None = None
    throughput: float | None = None
    throughput_unit: str | None = None
    staff_hours_week: float | None = None
    opening_hours: str | None = None
    declared_max_week: float | None = None
    places_source: SourceLevelIn | None = None
    staff_source: SourceLevelIn | None = None
    hours_source: SourceLevelIn | None = None
    declared_source: SourceLevelIn | None = None


class FacilityEditIn(BaseModel):
    """A manual edit from the admin form: add, update or close one facility."""

    municipality_id: str
    facility_id: str | None = Field(default=None, description="Empty for a new facility")
    close: bool = False
    comment: str = ""
    values: dict[str, str | float | None] = Field(
        default_factory=dict,
        description="Template columns (name, facility_type, x, y, quality, …); omitted ones keep "
        "their current value",
    )
    services: list[ServiceInputs] = Field(default_factory=list)


class HistoryEntryOut(BaseModel):
    """One approved change of a facility or a network edge."""

    changeset_id: int
    kind: str
    action: str
    fields: list[str]
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    source: str
    comment: str
    file_name: str | None
    created_at: datetime
    created_by_name: str | None
    decided_at: datetime | None
    decided_by_name: str | None
    decision_comment: str


class StudyAreaIn(BaseModel):
    """A study area of an installation."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")
    name: str = Field(min_length=1)
    core_municipalities: list[str] = Field(min_length=1)
    buffer_rule: Literal["travel_time", "whole_neighbouring_municipalities", "distance"] | None = (
        None
    )
    buffer_distance_m: float | None = Field(default=None, gt=0)
    buffer_time_limit_min: float | None = Field(
        default=None,
        gt=0,
        description="The study area's own time limit of the travel_time rule in minutes "
        "(OQ-28); empty: from its parameter set, or the hub setting (#307)",
    )


class PackageOut(BaseModel):
    """A package version of a study area."""

    id: int
    version: str
    status: Literal["building", "published", "failed"]
    bump: str
    created: date
    published_at: datetime | None
    archive_sha256: str | None
    bytes: int | None
    error: str | None
    job_id: str | None
    parameter_set_version: int | None = Field(
        default=None, description="Parameter set version the package carries (#121)"
    )
    requested_at: datetime
    checks: list[CheckOut] = Field(
        default_factory=list, description="Report of the build (for example public transport)"
    )


class ParameterChangesOut(BaseModel):
    """Rows a parameter set version adds, removes or changes against an earlier one."""

    added: list[str] = Field(description="Row labels, for example 't0 mode=walk group_id=G-OLD'")
    removed: list[str]
    changed: list[str]
    source_changed: bool


class PendingParametersOut(ParameterChangesOut):
    """The parameter set version the next package carries, against the last package's."""

    version: int
    previous_version: int | None


class MissingIdOut(BaseModel):
    """An id a parameter row names that the study area's package does not hold."""

    column: Literal["facility_id", "area_id"]
    id: str


class LeftOutRowOut(BaseModel):
    """A parameter row the package leaves out until its facility or area is in it."""

    row: str
    missing: list[MissingIdOut]


class UnmatchedRowOut(LeftOutRowOut):
    """A row of an upload naming a facility or area the package does not hold today."""

    line: int = Field(description="Line in values.csv (the header is line 1)")


class BufferLimitOut(BaseModel):
    """Time limit of a study area's travel_time buffer and where it comes from (OQ-28; #307)."""

    limit_min: float = Field(description="Minutes; buffer.time_limit_min of the next package")
    source: Literal["study_area", "parameter_set", "hub_setting"]
    parameter_set_version: int | None = Field(
        description="Version of the parameter set the limit was read from, or that gave none"
    )
    fallback: Literal["no_upper_bound", "no_t0"] | None = Field(
        description="Why the hub setting counts too: a walking or car T0 row has no "
        "upper bound (lognormal), or none has a value above 0"
    )


class BaseStepLimitOut(BaseModel):
    """A municipality whose base step ran with a smaller limit than the buffer's (#368, #399)."""

    municipality_id: str
    limit_min: float | None = Field(
        description="Time limit of its latest base step in minutes; null when that ran with "
        "another buffer rule, without a time limit"
    )


class PendingOut(BaseModel):
    """What the next version would change (the propagation list's draft)."""

    last: dict[str, Any] | None
    features: dict[str, dict[str, list[str]]]
    coverage: list[dict[str, Any]]
    changed: bool
    changelog: str
    parameters: PendingParametersOut | None = Field(
        default=None, description="Parameter set changes since the last package (#121)"
    )
    parameters_version: int | None = Field(
        default=None, description="Parameter set version the next package carries"
    )
    parameters_left_out: list[LeftOutRowOut] = Field(default_factory=list)
    checks: list[CheckOut] = Field(
        default_factory=list, description="What the next package lacks (warnings)"
    )
    buffer_limit: BufferLimitOut | None = Field(
        default=None, description="Buffer time limit of the next package (travel_time rule)"
    )
    buffer_limit_previous_min: float | None = Field(
        default=None, description="Buffer time limit of the last package, in minutes"
    )
    bump: str
    next_version: str


class StudyAreaOut(BaseModel):
    """A study area with its packages and whether an update is available."""

    id: str
    name: str
    core_municipalities: list[str]
    buffer_rule: str
    buffer_distance_m: float | None
    buffer_time_limit_min: float | None = Field(
        default=None,
        description="The study area's own time limit in minutes, if it has one (OQ-28)",
    )
    buffer_limit: BufferLimitOut | None = Field(
        default=None, description="The time limit in use and its source (travel_time rule)"
    )
    base_steps_below: list[BaseStepLimitOut] = Field(
        default_factory=list,
        description="Core municipalities, and municipalities with a facility in the buffer, whose "
        "base step ran with a smaller limit than buffer_limit: neighbours between the two may be "
        "missing from the hub",
    )
    buffer_municipalities: list[str]
    last_version: str | None
    update_available: bool
    pending: PendingOut
    packages: list[PackageOut]


class ParameterSourceIn(BaseModel):
    """The source an uploaded parameter set cites; it goes into the package manifest."""

    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    licence: str = Field(min_length=1)
    attribution: str = Field(min_length=1)


class ParameterSetIn(BaseModel):
    """An upload of a study area's parameter set (ADR 0021): both files and their source."""

    values_csv: str = Field(min_length=1, description="Content of values.csv")
    services_csv: str = Field(min_length=1, description="Content of services.csv")
    source: ParameterSourceIn
    keep_lines: list[int] = Field(
        default_factory=list,
        description="Lines of values.csv to keep although their facility or area is not in "
        "the package yet; other such rows are dropped",
    )
    comment: str = ""


class ParameterSummaryOut(BaseModel):
    """Rows of a parameter set."""

    values: int
    services: int
    per_parameter: dict[str, int]
    placeholders: int


class ParameterCheckOut(BaseModel):
    """The check of an upload, before it is saved."""

    summary: ParameterSummaryOut
    unmatched: list[UnmatchedRowOut]
    changes: ParameterChangesOut | None
    latest_version: int | None
    buffer_limit: BufferLimitOut | None = Field(
        default=None, description="Buffer time limit with this set (travel_time rule)"
    )
    base_steps_below: list[BaseStepLimitOut] = Field(
        default_factory=list,
        description="Core municipalities, and municipalities with a facility in the buffer, whose "
        "base step ran with a smaller limit than buffer_limit: neighbours between the two may be "
        "missing from the hub",
    )


class ParameterSetOut(BaseModel):
    """A stored version of a study area's parameter set."""

    id: int
    version: int
    source: ParameterSourceIn
    adopted_sources: list[ParameterSourceIn] = Field(
        default_factory=list,
        description="Sources of values adopted from municipal installations (ADR 0014 A10)",
    )
    sha256: str
    comment: str
    uploaded_at: datetime
    uploaded_by_name: str | None
    summary: ParameterSummaryOut
    kept_unmatched: list[UnmatchedRowOut]
    changes: ParameterChangesOut | None


class PublishIn(BaseModel):
    """A request to publish the next version (an optional line added to the changelog)."""

    comment: str = ""


class PublishOut(BaseModel):
    """The queued package assembly."""

    package_id: int
    version: str
    job_id: str


# --- Installations and their submissions (ADR 0014 Part A) -----------------------------------


class InstallationIn(BaseModel):
    """Registration of a municipal installation."""

    name: str = Field(min_length=1, max_length=100)
    study_area_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")


class InstallationOut(BaseModel):
    """A registered installation (never its token)."""

    id: uuid.UUID
    name: str
    study_area_id: str
    study_area_registered: bool
    active: bool
    token_issued_at: datetime | None
    revoked_at: datetime | None
    last_contact_at: datetime | None
    last_contact_address: str | None
    created_at: datetime


class TokenOut(BaseModel):
    """A newly issued installation token, shown once."""

    installation: InstallationOut
    token: str = Field(description="Shown only now; store it as SOLIDARITYNODE_HUB_TOKEN")


class SubmissionRowIn(BaseModel):
    """One sanitised row of the import template."""

    row: int
    values: dict[str, str]


class SubmissionIn(BaseModel):
    """Facility corrections sent by a municipal installation (personal data dropped there)."""

    kind: Literal["facilities"] = "facilities"
    id: uuid.UUID
    municipality_id: str
    base_package_version: str
    file_name: str = ""
    comment: str = ""
    complete_list: bool = False
    is_correction: bool = False
    submitted_by: str = Field(pattern=r"^u-[0-9a-f]{8}$", description="Pseudonymous user id")
    submitter_role: Literal["analyst", "admin"]
    rows: list[SubmissionRowIn] = Field(max_length=5000)
    based_on: dict[str, dict[str, Any]] = Field(
        default_factory=dict,
        description="Per facility id: its state in the package the change was based on",
    )


class ProposedRowIn(BaseModel):
    """One changed row of the installation's parameter set, in the columns of its file."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["values", "services"]
    row: dict[str, str]
    based_on: dict[str, str] | None = Field(
        description="The package row it replaces; empty when it adds a key"
    )
    source: str = Field(
        default="", max_length=500, description="Where a service configuration comes from"
    )


class ParameterSubmissionIn(BaseModel):
    """Parameter overrides sent by a municipal installation (ADR 0014 A10).

    Nothing else is accepted: an override computed from operation data has no field here,
    because it never leaves its installation.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["parameters"]
    id: uuid.UUID
    study_area_id: str
    base_package_version: str
    comment: str = Field(default="", max_length=500)
    submitted_by: str = Field(pattern=r"^u-[0-9a-f]{8}$", description="Pseudonymous user id")
    submitter_role: Literal["analyst", "admin"]
    rows: list[ProposedRowIn] = Field(min_length=1, max_length=2000)


class ParameterSubmissionSummaryOut(BaseModel):
    """A submission of parameter overrides in the list of those received."""

    id: int
    kind: Literal["parameters"] = "parameters"
    study_area_id: str
    installation_name: str
    status: Literal["pending", "approved", "rejected", "withdrawn"]
    row_count: int
    created_at: datetime


class ParameterSubmissionOut(ParameterSubmissionSummaryOut):
    """A submission of parameter overrides with its rows next to the package's values."""

    submission_uuid: uuid.UUID
    base_package_version: str
    comment: str
    submitted_by: str
    submitter_role: str
    offline: bool
    review_started_at: datetime | None
    review_started_by_name: str | None
    decided_at: datetime | None
    decided_by_name: str | None
    decision_comment: str
    adopted_version: int | None = Field(
        description="Version of the study area's parameter set that adopted the values"
    )
    proposals: ProposalsOut


class ParameterApproveIn(BaseModel):
    """Approval of a submission of parameter overrides."""

    comment: str = ""
    resolutions: dict[int, Literal["municipality", "hub"]] = Field(
        default_factory=dict,
        description="Per conflicting row number: adopt the municipality's value or keep the "
        "hub's (ADR 0014 A8)",
    )


class ConflictOut(BaseModel):
    """A conflicting item and how the hub resolved it."""

    facility_id: str | None
    row_no: int | None = Field(
        default=None, description="Of parameter overrides: the row's number, from 1"
    )
    fields: list[str]
    resolution: Literal["municipality", "hub"] | None


class SubmissionStatusOut(BaseModel):
    """The hub's view of one of the installation's submissions."""

    id: uuid.UUID
    kind: Literal["facilities", "parameters"] = "facilities"
    changeset_id: int = Field(
        description="The hub's number: of the changeset, or of the parameter submission"
    )
    state: Literal["pending_review", "rejected_by_validation", "approved", "rejected", "withdrawn"]
    comment: str
    decided_at: datetime | None
    decided_by: str | None
    review_started: bool
    summary: dict[str, int] | None
    errors: int
    entries: list[CheckOut]
    conflicts: list[ConflictOut]


class InstallationPackageOut(BaseModel):
    """A published package version of the installation's study area."""

    version: str
    created: date
    published_at: datetime | None
    archive_sha256: str
    bytes: int
    changes: str
    changeset_ids: list[int]
    parameter_submission_ids: list[int] = Field(
        default_factory=list,
        description="The installation's parameter submissions whose values the package holds",
    )


class InstallationInfoOut(BaseModel):
    """What the installation's token gives access to."""

    installation_id: uuid.UUID
    installation: str
    study_area_id: str
    study_area_registered: bool
    core_municipalities: list[str]
    packages: list[InstallationPackageOut]
