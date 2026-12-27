"""ORM mappings of the platform tables (migration 0003).

Geometry columns are not mapped: they are read and written with PostGIS SQL in
:mod:`solidaritynode_backend.packages` and :mod:`solidaritynode_backend.routers.data`.
Bulk feature and result rows use SQL as well; the ORM covers the records the API edits.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from solidaritynode_backend.db import Base

__all__ = [
    "DataVersion",
    "Job",
    "Run",
    "Scenario",
    "ScenarioVersion",
    "ServiceSearchDefault",
    "Session",
    "SignInToken",
    "User",
]

_JSON = JSON().with_variant(JSONB(), "postgresql")


class User(Base):
    """User account (ADR 0015, ADR 0023): ``admin``, ``analyst`` or ``viewer``.

    The email address is the sign-in identifier (lower case, unique); ``active`` is ``False``
    while an administrator has blocked the user. ``language`` is the interface and email
    language (``en``, ``el`` or ``None``).
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text, unique=True)
    language: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SignInToken(Base):
    """The pending sign-in link and code of a user (ADR 0023); only SHA-256 hashes.

    ``sends`` counts the sign-in e-mails since ``first_sent_at`` (at most one hour ago), for the
    sending limits.
    """

    __tablename__ = "sign_in_tokens"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    link_hash: Mapped[str] = mapped_column(Text, unique=True)
    code_hash: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sends: Mapped[int] = mapped_column(Integer, default=1)
    first_sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Session(Base):
    """Login session; only the SHA-256 of the token is stored."""

    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DataVersion(Base):
    """One imported data package version (ADR 0013)."""

    __tablename__ = "data_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    package_id: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    schema_version: Mapped[str] = mapped_column(Text)
    created: Mapped[date] = mapped_column(Date)
    srid: Mapped[int] = mapped_column(Integer)
    manifest: Mapped[dict[str, Any]] = mapped_column(_JSON)
    manifest_sha256: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(default=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    imported_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class Scenario(Base):
    """A scenario with an owner and visibility (ADR 0016); its content lives in versions."""

    __tablename__ = "scenarios"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    visibility: Mapped[str] = mapped_column(String)
    is_baseline: Mapped[bool] = mapped_column(default=False)
    latest_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ScenarioVersion(Base):
    """Immutable version of a scenario: name, description and the JSON overlay."""

    __tablename__ = "scenario_versions"

    scenario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scenarios.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    schema_version: Mapped[str] = mapped_column(Text)
    body: Mapped[dict[str, Any]] = mapped_column(_JSON)
    data_version_id: Mapped[int] = mapped_column(ForeignKey("data_versions.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class Job(Base):
    """A background job in the PostgreSQL queue (ADR 0006)."""

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    kind: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(_JSON)
    status: Mapped[str] = mapped_column(Text)
    progress: Mapped[float] = mapped_column(default=0.0)
    error: Mapped[str | None] = mapped_column(Text)
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    worker: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ParameterOverrideSet(Base):
    """One immutable version ``N`` of the installation's local overrides (ADR 0021; #120)."""

    __tablename__ = "parameter_override_sets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    package_id: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class ParameterOverrideRow(Base):
    """One row of an override set, in the columns of ``values.csv`` or ``services.csv``."""

    __tablename__ = "parameter_override_rows"

    set_id: Mapped[int] = mapped_column(ForeignKey("parameter_override_sets.id"), primary_key=True)
    row_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(Text)
    properties: Mapped[dict[str, Any]] = mapped_column(_JSON)
    replaces_sha256: Mapped[str | None] = mapped_column(Text)
    from_operation_data: Mapped[bool] = mapped_column(default=False)
    source: Mapped[str] = mapped_column(Text, default="")


class ServiceSearchDefault(Base):
    """One saved default of the service search (ADR 0025 stage 2; #241); the newest one applies.

    ``extra_minutes`` is how many minutes further than the nearest facility a person accepts to
    go, before they change it. Not a parameter of the model: no run reads it.
    """

    __tablename__ = "service_search_defaults"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    extra_minutes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class Run(Base):
    """Immutable record of one execution (ADR 0017); lifecycle lives in its job."""

    __tablename__ = "runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    scenario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scenarios.id"))
    scenario_version: Mapped[int] = mapped_column(Integer)
    data_version_id: Mapped[int] = mapped_column(ForeignKey("data_versions.id"))
    package_id: Mapped[str] = mapped_column(Text)
    package_version: Mapped[str] = mapped_column(Text)
    code_version: Mapped[str] = mapped_column(Text)
    model_id: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str] = mapped_column(Text)
    seed: Mapped[int] = mapped_column(BigInteger)
    config: Mapped[dict[str, Any]] = mapped_column(_JSON)
    input_hash: Mapped[str] = mapped_column(Text)
    is_baseline: Mapped[bool] = mapped_column(default=False)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    indicators: Mapped[list[dict[str, Any]] | None] = mapped_column(_JSON)
    diagnostics: Mapped[dict[str, Any] | None] = mapped_column(_JSON)
    samples_path: Mapped[str | None] = mapped_column(Text)
    samples_sha256: Mapped[str | None] = mapped_column(Text)
    seed_source: Mapped[str] = mapped_column(Text, default="given")
    samples_written_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    samples_keep: Mapped[bool] = mapped_column(default=False)
    samples_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    samples_recompute_job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id"))
    environment: Mapped[dict[str, Any] | None] = mapped_column(_JSON)
    reuse_refused: Mapped[str | None] = mapped_column(Text)
    samples_estimate_bytes: Mapped[int | None] = mapped_column(BigInteger)
    samples_limit_bytes: Mapped[int | None] = mapped_column(BigInteger)
    parameter_set_version: Mapped[str | None] = mapped_column(Text)
    parameter_set_sha256: Mapped[str | None] = mapped_column(Text)
    parameter_override_set: Mapped[int | None] = mapped_column(Integer)
    reference_period: Mapped[str | None] = mapped_column(Text)
    inputs_sha256: Mapped[str | None] = mapped_column(Text)
