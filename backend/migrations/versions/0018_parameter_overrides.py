"""Local overrides of the parameter set (ADR 0021 "Local overrides in an installation"; #120).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-14

Only in a municipal installation:

* ``parameter_override_sets``: immutable versions ``N = 1, 2, …`` of the installation's override
  set per package id, with who saved it and when (as scenario versions, ADR 0016);
* ``parameter_override_rows``: the rows of a set, in the columns of ``parameters/values.csv`` or
  ``parameters/services.csv`` (``kind``), each with the SHA-256 of the package row it replaced
  when saved (``NULL`` when it added a key) and whether it was computed from the installation's
  own operation data.

In every installation:

* ``runs.parameter_override_set``: the override set ``N`` a run used (``0`` for none; ``NULL`` for
  models that do not read the parameter set and for earlier runs).
"""

from collections.abc import Sequence

from alembic import op

from solidaritynode_backend.services.installation import stored_role

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the override sets (municipality) and the run column."""
    op.execute("ALTER TABLE runs ADD COLUMN parameter_override_set integer")
    if stored_role(op.get_bind()) != "municipality":
        return
    op.execute(
        """CREATE TABLE parameter_override_sets (
        id serial PRIMARY KEY,
        package_id text NOT NULL,
        version integer NOT NULL CHECK (version >= 1),
        note text NOT NULL DEFAULT '',
        created_at timestamptz NOT NULL DEFAULT now(),
        created_by integer REFERENCES users ON DELETE SET NULL,
        UNIQUE (package_id, version)
    )"""
    )
    op.execute(
        """CREATE TABLE parameter_override_rows (
        set_id integer NOT NULL REFERENCES parameter_override_sets ON DELETE CASCADE,
        row_no integer NOT NULL,
        kind text NOT NULL CHECK (kind IN ('values', 'services')),
        properties jsonb NOT NULL,
        replaces_sha256 text,
        from_operation_data boolean NOT NULL DEFAULT false,
        PRIMARY KEY (set_id, row_no)
    )"""
    )


def downgrade() -> None:
    """Drop the override sets and the run column."""
    if stored_role(op.get_bind()) == "municipality":
        op.execute("DROP TABLE parameter_override_rows")
        op.execute("DROP TABLE parameter_override_sets")
    op.execute("ALTER TABLE runs DROP COLUMN parameter_override_set")
