"""Hub study areas: a time limit only when the study area has its own (OQ-28; #307).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-25

Only in a hub database (as migration 0011). ``hub_study_areas.buffer_time_limit_min`` may now be
``NULL`` for the ``travel_time`` rule: the limit then comes from the study area's parameter set
(the largest upper value of its ``T₀``) or from ``SOLIDARITYNODE_HUB_BUFFER_TIME_LIMIT_MIN``.

Until now the setting's value was copied into every study area created without a limit. A stored
limit equal to the setting is therefore read as that copy and cleared; any other value stays the
study area's own.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from solidaritynode_backend.config import get_settings
from solidaritynode_backend.services.installation import stored_role

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Allow ``travel_time`` without a limit and clear the copies of the setting."""
    if stored_role(op.get_bind()) != "hub":
        return
    op.execute("ALTER TABLE hub_study_areas DROP CONSTRAINT hub_study_areas_buffer_time_limit_check")
    op.execute(
        "ALTER TABLE hub_study_areas ADD CONSTRAINT hub_study_areas_buffer_time_limit_check "
        "CHECK (buffer_rule = 'travel_time' OR buffer_time_limit_min IS NULL)"
    )
    op.get_bind().execute(
        sa.text(
            "UPDATE hub_study_areas SET buffer_time_limit_min = NULL "
            "WHERE buffer_time_limit_min = :limit"
        ),
        {"limit": get_settings().hub_buffer_time_limit_min},
    )


def downgrade() -> None:
    """Copy the setting back into study areas without their own limit."""
    if stored_role(op.get_bind()) != "hub":
        return
    op.get_bind().execute(
        sa.text(
            "UPDATE hub_study_areas SET buffer_time_limit_min = :limit "
            "WHERE buffer_rule = 'travel_time' AND buffer_time_limit_min IS NULL"
        ),
        {"limit": get_settings().hub_buffer_time_limit_min},
    )
    op.execute("ALTER TABLE hub_study_areas DROP CONSTRAINT hub_study_areas_buffer_time_limit_check")
    op.execute(
        "ALTER TABLE hub_study_areas ADD CONSTRAINT hub_study_areas_buffer_time_limit_check "
        "CHECK ((buffer_rule = 'travel_time') = (buffer_time_limit_min IS NOT NULL))"
    )
