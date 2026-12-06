"""Passwordless sign-in by email (ADR 0023, #158).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-06

* ``users.username`` becomes ``users.name``: the name shown in the platform (free text, not
  unique). Existing usernames are kept as names.
* ``users.email``: the sign-in identifier, unique, stored in lower case. Required for active
  users; a blocked user may have none.
* ``users.language``: interface and email language of the user (``en``, ``el`` or unset).
* ``users.password_hash`` is dropped: there are no passwords any more.
* ``sign_in_tokens``: the pending link and code of a user (at most one pair per user; asking
  again replaces it). Only SHA-256 hashes are stored. ``sends`` and ``first_sent_at`` count the
  sign-in e-mails of the current hour, for the sending limits (ADR 0023, amendment).
* ``login_throttle.kind`` also takes ``request``: sign-in e-mail requests per client address.

**Existing users need an email address.** The migration takes them from
``SOLIDARITYNODE_UPGRADE_USER_EMAILS`` (``name=email`` pairs separated by commas). With
``APP_ENV=development`` or ``test``, a user without one gets ``<name>@example.invalid``. Otherwise
the migration refuses to drop passwords while an active user has no address, and names them:
give their addresses in that variable, or block them before the upgrade and give them an address
afterwards.
"""

import os
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _upgrade_emails() -> dict[str, str]:
    """Return the ``name → email`` pairs of ``SOLIDARITYNODE_UPGRADE_USER_EMAILS``."""
    pairs: dict[str, str] = {}
    for item in os.environ.get("SOLIDARITYNODE_UPGRADE_USER_EMAILS", "").split(","):
        if not item.strip():
            continue
        name, sep, email = item.partition("=")
        email = email.strip().lower()
        if not sep or not name.strip() or not EMAIL.match(email):
            raise RuntimeError(
                "SOLIDARITYNODE_UPGRADE_USER_EMAILS: expected name=email pairs separated by "
                f"commas, got {item.strip()!r}"
            )
        pairs[name.strip()] = email
    return pairs


def upgrade() -> None:
    """Replace passwords by email sign-in."""
    conn = op.get_bind()
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_username_check")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_username_key")
    op.execute("ALTER TABLE users RENAME COLUMN username TO name")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT users_name_check "
        "CHECK (length(btrim(name)) BETWEEN 1 AND 100)"
    )
    op.execute("ALTER TABLE users ADD COLUMN email text")
    op.execute(
        "ALTER TABLE users ADD COLUMN language text CHECK (language IS NULL OR language IN "
        "('en', 'el'))"
    )

    given = _upgrade_emails()
    development = os.environ.get("APP_ENV", "development") in ("development", "test")
    rows = conn.execute(sa.text("SELECT id, name, active FROM users ORDER BY id")).all()
    missing: list[str] = []
    for user_id, name, active in rows:
        email = given.get(name)
        if email is None and development:
            email = f"{name.lower()}@example.invalid"
        if email is None:
            if active:
                missing.append(name)
            continue
        conn.execute(
            sa.text("UPDATE users SET email = :email WHERE id = :id"),
            {"email": email, "id": user_id},
        )
    if missing:
        raise RuntimeError(
            "Passwords are replaced by sign-in by email (ADR 0023), and these active users have "
            f"no email address: {', '.join(missing)}. Give their addresses in "
            "SOLIDARITYNODE_UPGRADE_USER_EMAILS (name=email pairs separated by commas) and "
            "upgrade again, or block them before upgrading and give them an address afterwards. "
            "Nothing was changed."
        )
    op.execute("CREATE UNIQUE INDEX users_email_key ON users (email)")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT users_email_check CHECK (CASE WHEN email IS NULL "
        "THEN NOT active ELSE email = lower(btrim(email)) AND email LIKE '%_@_%' END)"
    )
    op.execute("ALTER TABLE users DROP COLUMN password_hash")
    op.execute(
        """
        CREATE TABLE sign_in_tokens (
            user_id integer PRIMARY KEY REFERENCES users ON DELETE CASCADE,
            link_hash text NOT NULL UNIQUE,
            code_hash text NOT NULL,
            expires_at timestamptz NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            sends integer NOT NULL DEFAULT 1,
            first_sent_at timestamptz NOT NULL DEFAULT now()
        )"""
    )
    op.execute("ALTER TABLE login_throttle DROP CONSTRAINT login_throttle_kind_check")
    op.execute(
        "ALTER TABLE login_throttle ADD CONSTRAINT login_throttle_kind_check "
        "CHECK (kind IN ('account', 'address', 'request'))"
    )


def downgrade() -> None:
    """Go back to password columns, for a schema rollback only (restore a backup instead).

    Passwords cannot be restored: every user gets an unusable password hash and can sign in only
    after an administrator sets a new password with the earlier version. Names become usernames
    where they fit the old rule and are unique, otherwise ``user-<id>``. Email addresses and
    pending sign-ins are dropped.
    """
    op.execute("DROP TABLE sign_in_tokens")
    op.execute("DELETE FROM login_throttle WHERE kind = 'request'")
    op.execute("ALTER TABLE login_throttle DROP CONSTRAINT login_throttle_kind_check")
    op.execute(
        "ALTER TABLE login_throttle ADD CONSTRAINT login_throttle_kind_check "
        "CHECK (kind IN ('account', 'address'))"
    )
    op.execute("ALTER TABLE users DROP CONSTRAINT users_email_check")
    op.execute("DROP INDEX users_email_key")
    op.execute("ALTER TABLE users DROP COLUMN email")
    op.execute("ALTER TABLE users DROP COLUMN language")
    op.execute("ALTER TABLE users DROP CONSTRAINT users_name_check")
    op.execute("ALTER TABLE users RENAME COLUMN name TO username")
    op.execute(
        """
        UPDATE users u SET username = 'user-' || u.id
        WHERE u.username !~ '^[A-Za-z0-9_.-]{3,64}$'
           OR EXISTS (SELECT 1 FROM users o WHERE o.username = u.username AND o.id < u.id)
        """
    )
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT users_username_check "
        "CHECK (username ~ '^[A-Za-z0-9_.-]{3,64}$')"
    )
    op.execute("ALTER TABLE users ADD CONSTRAINT users_username_key UNIQUE (username)")
    op.execute("ALTER TABLE users ADD COLUMN password_hash text NOT NULL DEFAULT '!'")
    op.execute("ALTER TABLE users ALTER COLUMN password_hash DROP DEFAULT")
