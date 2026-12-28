"""The effect of a scenario stored with its run (ADR 0017, "Differences"; #43).

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-28

Per result value of a scenario run of ``paper1-service-gap`` 0.16.0 and later, ``run_results``
gets, next to the median without the scenario (``baseline``, there since 0003):

* ``baseline_low``, ``baseline_high``: the interval of the value without the scenario;
* ``difference``, ``difference_low``, ``difference_high``: the median and the interval of the
  draw-by-draw differences, at the quantile levels of the run;
* ``changed_share``: the share of draws in which the value changes.

Only summary values are stored, so they stay when the samples are deleted. Rows of earlier runs
keep these columns empty: runs are immutable.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = (
    "baseline_low",
    "baseline_high",
    "difference",
    "difference_low",
    "difference_high",
    "changed_share",
)


def upgrade() -> None:
    """Add the columns, empty for earlier runs."""
    for column in _COLUMNS:
        op.execute(f"ALTER TABLE run_results ADD COLUMN {column} double precision")


def downgrade() -> None:
    """Drop the columns."""
    for column in reversed(_COLUMNS):
        op.execute(f"ALTER TABLE run_results DROP COLUMN {column}")
