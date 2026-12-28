"""Hub: corrections of network edges as changesets (ADR 0024, DP-003; #188).

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-27

Only in a hub database (as migration 0011):

* ``hub_changesets`` takes the kind ``edge``: a correction of one network edge through the form;
* ``hub_changeset_items.edge_id`` names the edge (``facility_id`` stays empty);
* ``hub_processing_records`` takes the kinds ``network_changeset`` (an approved correction) and
  ``network_check`` (the connectivity check that runs after it).
"""

from collections.abc import Sequence

from alembic import op

from solidaritynode_backend.services.installation import stored_role

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RECORD_KINDS = "'onboarding_base', 'facility_changeset', 'package_publish'"
CHANGESET_KINDS = "'import', 'manual', 'submission'"


def _kinds(records: str, changesets: str) -> None:
    for table, kinds in (("hub_processing_records", records), ("hub_changesets", changesets)):
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {table}_kind_check")
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {table}_kind_check CHECK (kind IN ({kinds}))")


def upgrade() -> None:
    """Allow edge corrections."""
    if stored_role(op.get_bind()) != "hub":
        return
    _kinds(f"{RECORD_KINDS}, 'network_changeset', 'network_check'", f"{CHANGESET_KINDS}, 'edge'")
    op.execute("ALTER TABLE hub_changeset_items ADD COLUMN edge_id text")
    op.execute("CREATE INDEX hub_changeset_items_edge ON hub_changeset_items (edge_id)")


def downgrade() -> None:
    """Remove the edge changesets and their records; corrected edges keep their values."""
    if stored_role(op.get_bind()) != "hub":
        return
    op.execute("DELETE FROM hub_changesets WHERE kind = 'edge'")
    op.execute(
        "DELETE FROM hub_processing_records WHERE kind IN ('network_changeset', 'network_check')"
    )
    op.execute("DROP INDEX hub_changeset_items_edge")
    op.execute("ALTER TABLE hub_changeset_items DROP COLUMN edge_id")
    _kinds(RECORD_KINDS, CHANGESET_KINDS)
