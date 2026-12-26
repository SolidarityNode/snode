"""Hub sources: the layer type ``settlements`` (OQ-58; #274).

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-26

Only in a hub database (as migration 0011). A source of settlements (and building blocks) lets the
base step split a spatial unit that has residents in two municipalities.
"""

from collections.abc import Sequence

from alembic import op

from solidaritynode_backend.services.installation import stored_role

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TYPES = (
    "'boundaries', 'spatial_units', 'network', 'population', 'dem', 'transit', 'groups', "
    "'services', 'other'"
)


def _allow(types: str) -> None:
    op.execute("ALTER TABLE hub_sources DROP CONSTRAINT hub_sources_layer_type_check")
    op.execute(
        "ALTER TABLE hub_sources ADD CONSTRAINT hub_sources_layer_type_check "
        f"CHECK (layer_type IN ({types}))"
    )


def upgrade() -> None:
    """Allow the layer type ``settlements``."""
    if stored_role(op.get_bind()) == "hub":
        _allow(f"{TYPES}, 'settlements'")


def downgrade() -> None:
    """Forget it again; sources of this type become ``other`` (stored, not processed)."""
    if stored_role(op.get_bind()) != "hub":
        return
    op.execute("UPDATE hub_sources SET layer_type = 'other' WHERE layer_type = 'settlements'")
    _allow(TYPES)
