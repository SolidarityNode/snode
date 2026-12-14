"""Hub study areas: the buffer rule ``travel_time`` and its time limit (OQ-28 decision 1; #74).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-14

Only in a hub database (as migration 0011):

* ``hub_study_areas.buffer_rule`` also accepts ``travel_time``;
* ``hub_study_areas.buffer_time_limit_min``: the time limit of the ``travel_time`` rule, in
  minutes (the upper value of the car ``T₀``); ``NULL`` for the other rules.
"""

from collections.abc import Sequence

from alembic import op

from solidaritynode_backend.services.installation import stored_role

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Accept the ``travel_time`` rule and store its limit."""
    if stored_role(op.get_bind()) != "hub":
        return
    op.execute("ALTER TABLE hub_study_areas DROP CONSTRAINT hub_study_areas_buffer_rule_check")
    op.execute(
        "ALTER TABLE hub_study_areas ADD CONSTRAINT hub_study_areas_buffer_rule_check CHECK "
        "(buffer_rule IN ('travel_time', 'whole_neighbouring_municipalities', 'distance'))"
    )
    op.execute(
        "ALTER TABLE hub_study_areas ADD COLUMN buffer_time_limit_min double precision "
        "CHECK (buffer_time_limit_min > 0)"
    )
    op.execute(
        "ALTER TABLE hub_study_areas ADD CONSTRAINT hub_study_areas_buffer_time_limit_check "
        "CHECK ((buffer_rule = 'travel_time') = (buffer_time_limit_min IS NOT NULL))"
    )


def downgrade() -> None:
    """Back to the two earlier rules (a ``travel_time`` study area must be removed first)."""
    if stored_role(op.get_bind()) != "hub":
        return
    op.execute("ALTER TABLE hub_study_areas DROP CONSTRAINT hub_study_areas_buffer_time_limit_check")
    op.execute("ALTER TABLE hub_study_areas DROP COLUMN buffer_time_limit_min")
    op.execute("ALTER TABLE hub_study_areas DROP CONSTRAINT hub_study_areas_buffer_rule_check")
    op.execute(
        "ALTER TABLE hub_study_areas ADD CONSTRAINT hub_study_areas_buffer_rule_check CHECK "
        "(buffer_rule IN ('whole_neighbouring_municipalities', 'distance'))"
    )
