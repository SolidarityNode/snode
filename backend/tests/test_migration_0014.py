"""Migration 0014 (ADR 0023): passwords go, existing users need an email address."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from tests.conftest import BACKEND, DEFAULT_SERVER

USERS = (
    ("alice", "admin", True),
    ("bob", "analyst", True),
    ("old-viewer", "viewer", False),
)


@pytest.fixture
def at_0013(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Config, Any]]:
    """A fresh database at revision 0013 with three password users (one disabled)."""
    server = make_url(os.environ.get("SOLIDARITYNODE_TEST_DATABASE_URL", DEFAULT_SERVER))
    name = f"sn_mig_{uuid.uuid4().hex[:10]}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = server.set(database=name).render_as_string(hide_password=False)
    # Migrations read only the database URL and the role from the settings; migration 0014 reads
    # APP_ENV, which the tests set to production without a production configuration.
    monkeypatch.setattr(
        "solidaritynode_backend.config.get_settings",
        lambda: SimpleNamespace(database_url=SecretStr(url), deployment_mode="municipality"),
    )
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(cfg, "0013")
    engine = create_engine(url)
    with engine.begin() as conn:
        for username, role, active in USERS:
            conn.execute(
                text(
                    "INSERT INTO users (username, password_hash, role, active) "
                    "VALUES (:u, '$argon2id$x', :r, :a)"
                ),
                {"u": username, "r": role, "a": active},
            )
    yield cfg, engine
    engine.dispose()
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


def _users(engine: Any) -> list[tuple[str, str | None, bool]]:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT name, email, active FROM users ORDER BY id"))
        return [(r.name, r.email, r.active) for r in rows]


def test_refuses_while_an_active_user_has_no_email(
    at_0013: tuple[Config, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, engine = at_0013
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SOLIDARITYNODE_UPGRADE_USER_EMAILS", "alice=Alice@Example.gr")
    with pytest.raises(RuntimeError, match="no email address: bob\\.") as refused:
        command.upgrade(cfg, "head")
    assert "old-viewer" not in str(refused.value)  # a disabled user may stay without one
    with engine.connect() as conn:  # nothing was changed
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0013"
    assert "password_hash" in {c["name"] for c in inspect(engine).get_columns("users")}


def test_takes_the_given_addresses_and_drops_passwords(
    at_0013: tuple[Config, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, engine = at_0013
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "SOLIDARITYNODE_UPGRADE_USER_EMAILS", "alice=Alice@Example.gr, bob=bob@example.gr"
    )
    command.upgrade(cfg, "head")
    assert _users(engine) == [
        ("alice", "alice@example.gr", True),
        ("bob", "bob@example.gr", True),
        ("old-viewer", None, False),
    ]
    columns = {c["name"] for c in inspect(engine).get_columns("users")}
    assert "password_hash" not in columns
    assert "sign_in_tokens" in inspect(engine).get_table_names()
    with engine.begin() as conn, pytest.raises(Exception, match="users_email_check"):
        conn.execute(text("UPDATE users SET active = true WHERE name = 'old-viewer'"))


def test_development_gives_example_invalid_addresses(
    at_0013: tuple[Config, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, engine = at_0013
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("SOLIDARITYNODE_UPGRADE_USER_EMAILS", raising=False)
    command.upgrade(cfg, "head")
    assert [email for _, email, _ in _users(engine)] == [
        "alice@example.invalid",
        "bob@example.invalid",
        "old-viewer@example.invalid",
    ]


def test_downgrade_gives_back_password_columns_with_unusable_passwords(
    at_0013: tuple[Config, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, engine = at_0013
    monkeypatch.setenv("APP_ENV", "development")
    command.upgrade(cfg, "head")
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET name = 'Bob Smith' WHERE name = 'bob'"))
        conn.execute(text("UPDATE users SET name = 'alice' WHERE name = 'old-viewer'"))
    command.downgrade(cfg, "0013")
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id, username, password_hash FROM users ORDER BY id")).all()
    assert [(r.username, r.password_hash) for r in rows] == [
        ("alice", "!"),
        (f"user-{rows[1].id}", "!"),  # "Bob Smith" does not fit the old rule
        (f"user-{rows[2].id}", "!"),  # a second "alice"
    ]
    assert "sign_in_tokens" not in inspect(engine).get_table_names()
    command.upgrade(cfg, "head")  # and up again
