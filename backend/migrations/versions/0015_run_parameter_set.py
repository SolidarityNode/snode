"""Runs record the parameter set and the reference period (ADR 0021, ADR 0017; #72).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-13

* ``runs.parameter_set_version``: ``<package_id> <package version>+local.<N>`` of the effective
  parameter set, for models that read it (``paper1-service-gap``); ``NULL`` otherwise.
* ``runs.parameter_set_sha256``: SHA-256 of the effective rows (ADR 0021).
* ``runs.reference_period``: ``P1W`` for Paper 1 runs (Spec 01 R4).

All three enter the run's input hash when set; existing runs keep ``NULL`` and their hash.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the parameter-set columns."""
    op.execute("ALTER TABLE runs ADD COLUMN parameter_set_version text")
    op.execute("ALTER TABLE runs ADD COLUMN parameter_set_sha256 text")
    op.execute("ALTER TABLE runs ADD COLUMN reference_period text")


def downgrade() -> None:
    """Drop the parameter-set columns."""
    op.execute("ALTER TABLE runs DROP COLUMN reference_period")
    op.execute("ALTER TABLE runs DROP COLUMN parameter_set_sha256")
    op.execute("ALTER TABLE runs DROP COLUMN parameter_set_version")
