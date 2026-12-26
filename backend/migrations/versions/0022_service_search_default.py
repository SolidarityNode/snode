"""The default of the service search: minutes accepted to go further (ADR 0025 stage 2; #241).

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-26

Only in a municipal installation: ``service_search_defaults``, one row per change, with who saved
it and when; the newest row applies, and 0 minutes until there is one (OQ-57). Kept apart from the
parameter set, because it is not a parameter of the model.
"""

from collections.abc import Sequence

from alembic import op

from solidaritynode_backend.services.installation import stored_role

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the table (municipality)."""
    if stored_role(op.get_bind()) != "municipality":
        return
    op.execute(
        """CREATE TABLE service_search_defaults (
        id serial PRIMARY KEY,
        extra_minutes integer NOT NULL CHECK (extra_minutes >= 0),
        created_at timestamptz NOT NULL DEFAULT now(),
        created_by integer REFERENCES users ON DELETE SET NULL
    )"""
    )


def downgrade() -> None:
    """Drop the table."""
    if stored_role(op.get_bind()) == "municipality":
        op.execute("DROP TABLE service_search_defaults")
