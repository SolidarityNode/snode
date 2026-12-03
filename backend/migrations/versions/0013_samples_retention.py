"""Retention of run samples: expiry, keep, deletion and recompute (ADR 0017, #41).

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-03

* ``runs.samples_written_at``: when the run's samples file was last written (by the run or by a
  recompute); the expiry is this plus the retention period. Existing runs with samples take
  their job's finish time.
* ``runs.samples_keep``: set by an administrator; the retention job never deletes these samples.
* ``runs.samples_deleted_at``: when the retention job deleted the samples file (``NULL`` while it
  exists). Summaries stay.
* ``runs.samples_recompute_job_id``: the latest job that recomputes the samples into this run.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the retention columns and backfill the write time of existing samples."""
    op.execute("ALTER TABLE runs ADD COLUMN samples_written_at timestamptz")
    op.execute("ALTER TABLE runs ADD COLUMN samples_keep boolean NOT NULL DEFAULT false")
    op.execute("ALTER TABLE runs ADD COLUMN samples_deleted_at timestamptz")
    op.execute("ALTER TABLE runs ADD COLUMN samples_recompute_job_id uuid REFERENCES jobs (id)")
    op.execute(
        "UPDATE runs SET samples_written_at = jobs.finished_at FROM jobs "
        "WHERE jobs.id = runs.job_id AND runs.samples_path IS NOT NULL"
    )


def downgrade() -> None:
    """Drop the retention columns."""
    op.execute("ALTER TABLE runs DROP COLUMN samples_recompute_job_id")
    op.execute("ALTER TABLE runs DROP COLUMN samples_deleted_at")
    op.execute("ALTER TABLE runs DROP COLUMN samples_keep")
    op.execute("ALTER TABLE runs DROP COLUMN samples_written_at")
