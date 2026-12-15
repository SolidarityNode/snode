"""Hub parameter sets per study area (ADR 0021, schema 2.1; #121, DP-006).

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-15

Only in a hub database (as migration 0011):

* ``hub_parameter_sets``: the versions of a study area's parameter set (``values.csv`` and
  ``services.csv`` as stored, the source they cite, rows kept although their facility or area is
  not in the study area yet); a version is never changed or deleted (database trigger);
* ``hub_packages.parameter_set_id``: the version a package carries (``NULL`` without one).
"""

from collections.abc import Sequence

from alembic import op

from solidaritynode_backend.services.installation import stored_role

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the parameter set versions and link packages to them."""
    if stored_role(op.get_bind()) != "hub":
        return
    op.execute(
        """
        CREATE TABLE hub_parameter_sets (
            id serial PRIMARY KEY,
            study_area_id text NOT NULL REFERENCES hub_study_areas,
            version integer NOT NULL CHECK (version > 0),
            values_csv text NOT NULL,
            services_csv text NOT NULL,
            source jsonb NOT NULL,
            kept_unmatched jsonb NOT NULL DEFAULT '[]'::jsonb,
            sha256 text NOT NULL,
            comment text NOT NULL DEFAULT '',
            uploaded_at timestamptz NOT NULL DEFAULT now(),
            uploaded_by integer REFERENCES users ON DELETE SET NULL,
            UNIQUE (study_area_id, version)
        )"""
    )
    op.execute(
        """
        CREATE FUNCTION hub_parameter_sets_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'parameter set % version % is immutable',
                OLD.study_area_id, OLD.version;
        END $$"""
    )
    op.execute(
        """
        CREATE TRIGGER hub_parameter_sets_immutable BEFORE UPDATE OR DELETE
            ON hub_parameter_sets
            FOR EACH ROW EXECUTE FUNCTION hub_parameter_sets_immutable()"""
    )
    op.execute(
        "ALTER TABLE hub_packages ADD COLUMN parameter_set_id integer "
        "REFERENCES hub_parameter_sets"
    )


def downgrade() -> None:
    """Drop the parameter sets (packages keep their files)."""
    if stored_role(op.get_bind()) != "hub":
        return
    op.execute("ALTER TABLE hub_packages DROP COLUMN parameter_set_id")
    op.execute("DROP TABLE hub_parameter_sets")
    op.execute("DROP FUNCTION hub_parameter_sets_immutable()")
