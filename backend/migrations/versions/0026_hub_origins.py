"""Hub: the origins of the spatial units, as a source and as features (R13a, OQ-51; #194).

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-28

Only in a hub database (as migration 0011). A source of the layer type ``origins`` gives each
spatial unit its places of residence with their share of its residents; the base step stores them
as features of the layer ``origins``.
"""

from collections.abc import Sequence

from alembic import op

from solidaritynode_backend.services.installation import stored_role

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TYPES = (
    "'boundaries', 'spatial_units', 'network', 'population', 'dem', 'transit', 'groups', "
    "'services', 'other', 'settlements'"
)
LAYERS = "'municipalities', 'spatial_units', 'facilities', 'network_nodes', 'network_edges'"


def _allow(types: str, layers: str) -> None:
    for table, column, values in (
        ("hub_sources", "layer_type", types),
        ("hub_features", "layer", layers),
    ):
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {table}_{column}_check")
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT {table}_{column}_check "
            f"CHECK ({column} IN ({values}))"
        )


def upgrade() -> None:
    """Allow the layer type and the layer ``origins``."""
    if stored_role(op.get_bind()) == "hub":
        _allow(f"{TYPES}, 'origins'", f"{LAYERS}, 'origins'")


def downgrade() -> None:
    """Forget them; the features are deleted, the sources become ``other`` (not processed)."""
    if stored_role(op.get_bind()) != "hub":
        return
    op.execute("ALTER TABLE hub_features DISABLE TRIGGER hub_features_no_delete")
    op.execute("DELETE FROM hub_features WHERE layer = 'origins'")
    op.execute("ALTER TABLE hub_features ENABLE TRIGGER hub_features_no_delete")
    op.execute("UPDATE hub_sources SET layer_type = 'other' WHERE layer_type = 'origins'")
    _allow(TYPES, LAYERS)
