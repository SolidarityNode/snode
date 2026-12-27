"""Submissions of parameter overrides to the hub (ADR 0014 A10, ADR 0021; #122).

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-27

Each part is created only in a database of its role (``stored_role``):

* **municipality**: ``submissions`` takes the kind ``parameters``, which belongs to the study
  area and not to one municipality (``municipality_id`` is empty) and names the override set it
  came from (``override_set``); ``parameter_override_rows.source`` is where a service
  configuration comes from (``services.csv`` has no such column);
* **hub**: ``hub_parameter_submissions`` (one row per submission of parameter overrides received,
  with its review and, once approved, the parameter set version that adopted it) and
  ``hub_parameter_sets.adopted_sources`` (the sources of adopted values, cited by the package
  next to the source of the uploaded files).
"""

from collections.abc import Sequence

from alembic import op

from solidaritynode_backend.services.installation import stored_role

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MUNICIPALITY = [
    "ALTER TABLE submissions DROP CONSTRAINT submissions_kind_check",
    "ALTER TABLE submissions ADD CONSTRAINT submissions_kind_check "
    "CHECK (kind IN ('import', 'manual', 'parameters'))",
    "ALTER TABLE submissions ALTER COLUMN municipality_id DROP NOT NULL",
    "ALTER TABLE submissions ADD COLUMN override_set integer",
    "ALTER TABLE submissions ADD CONSTRAINT submissions_subject_check CHECK "
    "(CASE WHEN kind = 'parameters' THEN override_set IS NOT NULL AND municipality_id IS NULL "
    "ELSE override_set IS NULL AND municipality_id IS NOT NULL END)",
    "ALTER TABLE parameter_override_rows ADD COLUMN source text NOT NULL DEFAULT ''",
]

HUB = [
    """
    CREATE TABLE hub_parameter_submissions (
        id serial PRIMARY KEY,
        submission_uuid uuid NOT NULL UNIQUE,
        installation_id uuid NOT NULL REFERENCES hub_installations,
        study_area_id text NOT NULL REFERENCES hub_study_areas,
        status text NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'approved', 'rejected', 'withdrawn')),
        base_package_version text NOT NULL,
        rows jsonb NOT NULL,
        comment text NOT NULL DEFAULT '',
        submitted_by text NOT NULL,
        submitter_role text NOT NULL,
        offline boolean NOT NULL DEFAULT false,
        created_at timestamptz NOT NULL DEFAULT now(),
        review_started_at timestamptz,
        review_started_by integer REFERENCES users ON DELETE SET NULL,
        decided_at timestamptz,
        decided_by integer REFERENCES users ON DELETE SET NULL,
        decision_comment text NOT NULL DEFAULT '',
        resolutions jsonb NOT NULL DEFAULT '{}'::jsonb,
        adopted_version integer
    )""",
    "ALTER TABLE hub_parameter_sets ADD COLUMN adopted_sources jsonb NOT NULL "
    "DEFAULT '[]'::jsonb",
]


def upgrade() -> None:
    """Create the part of the current role."""
    role = stored_role(op.get_bind())
    for ddl in HUB if role == "hub" else MUNICIPALITY if role == "municipality" else []:
        op.execute(ddl)


def downgrade() -> None:
    """Drop the part of the current role (submissions of parameters are lost)."""
    role = stored_role(op.get_bind())
    if role == "hub":
        op.execute("ALTER TABLE hub_parameter_sets DROP COLUMN adopted_sources")
        op.execute("DROP TABLE hub_parameter_submissions")
    elif role == "municipality":
        op.execute("ALTER TABLE parameter_override_rows DROP COLUMN source")
        op.execute("DELETE FROM submissions WHERE kind = 'parameters'")
        op.execute("ALTER TABLE submissions DROP CONSTRAINT submissions_subject_check")
        op.execute("ALTER TABLE submissions DROP COLUMN override_set")
        op.execute("ALTER TABLE submissions ALTER COLUMN municipality_id SET NOT NULL")
        op.execute("ALTER TABLE submissions DROP CONSTRAINT submissions_kind_check")
        op.execute(
            "ALTER TABLE submissions ADD CONSTRAINT submissions_kind_check "
            "CHECK (kind IN ('import', 'manual'))"
        )
