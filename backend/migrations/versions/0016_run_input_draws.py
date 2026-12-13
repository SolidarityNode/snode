"""Runs record the checksum of their input draws file (R26, ADR 0008; #75).

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-13

* ``runs.inputs_sha256``: SHA-256 of ``inputs.parquet``, the draws of every uncertain input of
  the run, next to its ``samples.parquet``; ``NULL`` for runs whose model reports no input draws
  and for runs stored before this revision.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the input draws checksum."""
    op.execute("ALTER TABLE runs ADD COLUMN inputs_sha256 text")


def downgrade() -> None:
    """Drop the input draws checksum."""
    op.execute("ALTER TABLE runs DROP COLUMN inputs_sha256")
