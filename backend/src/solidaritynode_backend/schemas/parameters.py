"""API shapes of the parameter set screen and its local overrides (ADR 0021; #120)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

SubmissionStatus = Literal[
    "draft",
    "sent",
    "received",
    "rejected_by_validation",
    "pending_review",
    "approved",
    "rejected",
    "published",
    "imported",
    "withdrawn",
]
"""Status of a submission to the hub (ADR 0014 A4)."""

Cell = str | float | int | bool | None


class OverrideIn(BaseModel):
    """One override row in the columns of ``parameters/values.csv`` or ``services.csv``."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["values", "services"]
    row: dict[str, Cell] = Field(description="Column name to value; missing columns are empty")
    from_operation_data: bool = Field(
        default=False, description="Computed from the installation's own operation data"
    )
    source: str = Field(
        default="",
        max_length=500,
        description="Where a service configuration comes from; a values row has its own column",
    )

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if self.kind == "values" and self.source:
            raise ValueError("a values row has its source in its own column")
        return self


class OverrideSetIn(BaseModel):
    """A whole override set: saving it creates the next immutable version ``N``."""

    model_config = ConfigDict(extra="forbid")

    overrides: list[OverrideIn] = Field(default_factory=list)
    note: str = Field(default="", max_length=500)


class DescribeIn(BaseModel):
    """One ``values.csv`` row to describe in words (median and 90 % interval)."""

    model_config = ConfigDict(extra="forbid")

    row: dict[str, Cell]


class DescribeOut(BaseModel):
    """Median and 90 % interval of a row, in its unit (Spec 01 R30)."""

    median: float
    low: float
    high: float


class ProblemsOut(BaseModel):
    """Problems of an override set, each naming its row; empty when valid."""

    problems: list[str]


class OverrideOut(BaseModel):
    """One row of a saved override set."""

    kind: Literal["values", "services"]
    row: dict[str, str]
    from_operation_data: bool
    source: str = Field(default="", description="Of a service configuration")


class ValueRowOut(BaseModel):
    """One row of the effective ``values.csv``, with the package row it replaces or adds to."""

    parameter: str
    key: dict[str, str] = Field(description="The filled key columns")
    effective: dict[str, str]
    package: dict[str, str] | None = Field(description="The package row with this key, if any")
    overridden: bool
    local_only: bool = Field(
        default=False,
        description="A local value computed from operation data: never sent to the hub",
    )
    median: float | None
    low: float | None
    high: float | None
    widened_by: float | None = Field(
        default=None,
        description="For an expert's range: the factor that widens it when drawn (OQ-45); "
        "``median``, ``low`` and ``high`` describe the widened range, the row keeps what the "
        "expert said",
    )


class ServiceRowOut(BaseModel):
    """One row of the effective ``services.csv``."""

    service_id: str
    effective: dict[str, str]
    package: dict[str, str] | None
    overridden: bool
    local_only: bool = Field(
        default=False,
        description="A local value computed from operation data: never sent to the hub",
    )


class SetSubmissionOut(BaseModel):
    """The submission an override set became (ADR 0014 A10)."""

    id: uuid.UUID
    status: SubmissionStatus
    published_in: str | None


class OverrideSetOut(BaseModel):
    """One saved override set (history)."""

    version: int
    created_at: datetime
    created_by: str | None
    note: str
    rows: int
    local_only: int = Field(
        default=0, description="Rows computed from operation data, which stay in the installation"
    )
    submission: SetSubmissionOut | None = Field(
        default=None,
        description="Its submission to the hub; empty for viewers and when nothing was sent",
    )


class ReconciledOut(BaseModel):
    """An override to keep or drop after a package change."""

    row_no: int
    kind: Literal["values", "services"]
    row: dict[str, str]
    status: Literal["changed", "matches", "removed", "unresolved"]
    package_row: dict[str, str] | None


class ParameterInfoOut(BaseModel):
    """What the schema allows for one parameter code (ADR 0021), for the entry form."""

    code: str
    required: list[str] = Field(description="Key columns a row of this parameter must fill")
    optional: list[str] = Field(
        description="Key columns a row may fill to apply to fewer cells (ADR 0021)"
    )
    families: list[str] = Field(description="Distribution families allowed for this parameter")
    share: bool = Field(description="A share in [0, 1]: shown as a percentage")
    unit: str = Field(
        description="Unit; empty for productivity, whose unit depends on the component"
    )


class ParameterSetOut(BaseModel):
    """The effective parameter set of the active data version (ADR 0021)."""

    data_version_id: int
    package_id: str
    package_version: str
    version: str = Field(description="<package_id> <version>+local.<N>")
    sha256: str
    override_set: int
    can_edit: bool
    values: list[ValueRowOut]
    services: list[ServiceRowOut]
    overrides: list[OverrideOut] = Field(description="Rows of the current override set")
    sets: list[OverrideSetOut]
    reconcile: list[ReconciledOut]
    parameters: list[ParameterInfoOut]


class SavedOut(BaseModel):
    """The override set just saved."""

    override_set: int
    version: str
    submission: SetSubmissionOut | None = Field(
        default=None, description="The submission it became; empty when nothing goes to the hub"
    )


class RangeOut(BaseModel):
    """Median and 90 % interval of a values row as it is drawn, in its unit (Spec 01 R30)."""

    median: float
    low: float
    high: float


class ProposalRowOut(BaseModel):
    """One changed row proposed to the hub, next to the package's value (ADR 0014 A10)."""

    row_no: int
    kind: Literal["values", "services"]
    row: dict[str, str]
    source: str = Field(
        default="", description="Of a service row; empty when it stays in the installation"
    )
    range: RangeOut | None = Field(description="Empty for a service row, which has no range")
    package_row: dict[str, str] | None = Field(
        description="The row of the municipality's package it replaces; empty when it adds one"
    )
    package_range: RangeOut | None
    hub_row: dict[str, str] | None = Field(
        default=None, description="Of a conflict: the hub's row since then (empty: none any more)"
    )
    hub_range: RangeOut | None = None
    conflict: bool = Field(
        default=False, description="The hub changed this row since the municipality's package"
    )
    resolution: Literal["municipality", "hub"] | None = None


class GroupNameOut(BaseModel):
    """Name of a group, to say what a row applies to."""

    group_id: str
    name: str


class ServiceNameOut(BaseModel):
    """Name of a service, to say what a row applies to."""

    service_id: str
    name: str


class ProposalsOut(BaseModel):
    """The rows of a submission of parameter overrides, with the words to show them."""

    rows: list[ProposalRowOut]
    groups: list[GroupNameOut]
    services: list[ServiceNameOut]
    parameters: list[ParameterInfoOut]
