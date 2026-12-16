"""Sign-in by email, sessions, users, profile and role permissions (ADR 0015, ADR 0023)."""

from __future__ import annotations

import hashlib
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from solidaritynode_backend.cli import seed_demo_users
from tests.conftest import (
    CLOSE_E02,
    code_in,
    email_of,
    import_version,
    link_token_in,
    login,
    outbox,
)

SENT = "if the address is registered, we sent a link and a code to it; they expire in 15 minutes"


def _ask(client: TestClient, email: str, **extra: Any) -> Any:
    return client.post("/auth/request", json={"email": email, **extra})


def test_sign_in_with_the_code_logout_and_me(app: Any, users: Any) -> None:
    client = TestClient(app)
    box = outbox(app)
    assert client.get("/auth/me").status_code == 401
    asked = _ask(client, " Analyst@Example.invalid ")  # trimmed, any case
    assert (asked.status_code, asked.json()) == (
        202,
        {"detail": SENT, "minutes": 15, "resend_seconds": 0},
    )
    mail = box.last_to(email_of("analyst"))
    assert mail.subject == "Sign in to SN Kintsugi"
    assert "http://127.0.0.1:8080/sign-in#" in mail.body
    code = code_in(mail.body)
    ok = client.post("/auth/code", json={"email": email_of("analyst"), "code": code})
    assert ok.status_code == 200
    cookie = ok.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    me = client.get("/auth/me").json()
    assert me == {
        "id": users["analyst"],
        "name": "analyst",
        "email": "analyst@example.invalid",
        "role": "analyst",
        "active": True,
        "language": None,
    }
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/auth/me").status_code == 401


def test_unknown_and_blocked_addresses_get_the_same_answer_and_no_email(
    app: Any, users: Any, db: Any
) -> None:
    client = TestClient(app)
    box = outbox(app)
    known = _ask(client, email_of("viewer"))
    assert len(box.sent) == 1
    unknown = _ask(client, "nobody@example.invalid")
    not_an_address = _ask(client, "not-an-address")
    db.execute(text("UPDATE users SET active = false WHERE id = :id"), {"id": users["viewer"]})
    db.commit()
    blocked = _ask(client, email_of("viewer"))
    for answer in (unknown, not_an_address, blocked):
        assert (answer.status_code, answer.json()) == (known.status_code, known.json())
    assert len(box.sent) == 1  # no email to unknown or blocked addresses
    code = code_in(box.sent[0].body)
    refused = client.post("/auth/code", json={"email": email_of("viewer"), "code": code})
    assert (refused.status_code, refused.json()["detail"]) == (401, "wrong or expired code")


def test_the_link_signs_in_once_and_uses_up_the_code(app: Any, users: Any) -> None:
    client = TestClient(app)
    box = outbox(app)
    _ask(client, email_of("viewer"))
    body = box.last_to(email_of("viewer")).body
    token, code = link_token_in(body), code_in(body)
    ok = client.post("/auth/link", json={"token": token})
    assert (ok.status_code, ok.json()["name"]) == (200, "viewer")
    other = TestClient(app)
    again = other.post("/auth/link", json={"token": token})
    assert again.status_code == 401
    assert again.json()["detail"].startswith("this sign-in link has expired or was already used")
    used = other.post("/auth/code", json={"email": email_of("viewer"), "code": code})
    assert used.status_code == 401  # link and code work once, together


def test_the_code_works_once_and_expires_after_15_minutes(app: Any, users: Any, db: Any) -> None:
    client = TestClient(app)
    box = outbox(app)
    _ask(client, email_of("analyst"))
    code = code_in(box.last_to(email_of("analyst")).body)
    body = {"email": email_of("analyst"), "code": code}
    assert client.post("/auth/code", json=body).status_code == 200
    assert TestClient(app).post("/auth/code", json=body).status_code == 401
    _ask(client, email_of("analyst"))
    fresh = box.last_to(email_of("analyst")).body
    minutes = db.execute(
        text("SELECT extract(epoch FROM expires_at - created_at) / 60 FROM sign_in_tokens")
    ).scalar_one()
    assert round(float(minutes)) == 15
    db.execute(text("UPDATE sign_in_tokens SET expires_at = now() - interval '1 second'"))
    db.commit()
    late = {"email": email_of("analyst"), "code": code_in(fresh)}
    assert TestClient(app).post("/auth/code", json=late).status_code == 401
    assert (
        TestClient(app).post("/auth/link", json={"token": link_token_in(fresh)}).status_code == 401
    )


def test_asking_again_replaces_the_link_and_the_code(app: Any, users: Any) -> None:
    client = TestClient(app)
    box = outbox(app)
    _ask(client, email_of("analyst"))
    first = box.last_to(email_of("analyst")).body
    _ask(client, email_of("analyst"))
    second = box.last_to(email_of("analyst")).body
    assert (
        TestClient(app).post("/auth/link", json={"token": link_token_in(first)}).status_code == 401
    )
    if code_in(first) != code_in(second):
        old = {"email": email_of("analyst"), "code": code_in(first)}
        assert TestClient(app).post("/auth/code", json=old).status_code == 401
    assert client.post("/auth/link", json={"token": link_token_in(second)}).status_code == 200


def test_only_hashes_of_links_and_codes_are_stored(app: Any, users: Any, db: Any) -> None:
    client = TestClient(app)
    box = outbox(app)
    _ask(client, email_of("viewer"))
    body = box.last_to(email_of("viewer")).body
    token, code = link_token_in(body), code_in(body)
    row = db.execute(text("SELECT * FROM sign_in_tokens")).mappings().one()
    stored = " ".join(str(v) for v in row.values())
    assert token not in stored
    assert code not in stored.replace(row["link_hash"], "").replace(row["code_hash"], "")
    assert row["link_hash"] == hashlib.sha256(token.encode()).hexdigest()


def test_no_password_is_left_in_the_api_or_the_database(app: Any, engine: Any) -> None:
    spec = TestClient(app).get("/openapi.json").text.lower()
    assert "password" not in spec
    assert "/auth/login" not in spec
    columns = {c["name"] for c in inspect(engine).get_columns("users")}
    assert columns == {"id", "name", "email", "language", "role", "active", "created_at"}


def test_every_data_endpoint_requires_login(app: Any, users: Any) -> None:
    client = TestClient(app)
    for path in ("/scenarios", "/runs", "/data-versions", "/users", "/packages/available"):
        assert client.get(path).status_code == 401, path
    assert client.get("/config").status_code == 200


def test_config_names_the_model_of_new_runs(app: Any) -> None:
    """Every run on a package with a parameter set uses Paper 1, scenarios too (#72, #78)."""
    config = TestClient(app).get("/config").json()
    assert (config["model_id"], config["model_version"]) == ("paper1-service-gap", "0.10.0")
    assert config["model_diagnostic"] is False
    assert (config["scenario_model_id"], config["scenario_model_version"]) == (
        "paper1-service-gap",
        "0.10.0",
    )
    assert config["scenario_model_diagnostic"] is False


def test_role_permissions(app, users, as_admin, as_analyst, as_viewer) -> None:  # type: ignore[no-untyped-def]
    import_version(as_admin, "1.0.0")
    # Users and packages: admin only.
    assert as_admin.get("/users").status_code == 200
    assert as_analyst.get("/users").status_code == 403
    assert as_viewer.get("/packages/available").status_code == 403
    assert as_analyst.post("/packages/import", json={"name": "demo-1.1.0"}).status_code == 403
    # Viewers cannot create scenarios; analysts can.
    assert as_viewer.post("/scenarios", json=CLOSE_E02).status_code == 403
    shared = as_analyst.post("/scenarios", json=CLOSE_E02).json()
    private = as_analyst.post("/scenarios", json={**CLOSE_E02, "visibility": "private"}).json()
    viewer_ids = {s["id"] for s in as_viewer.get("/scenarios").json()}
    assert shared["id"] in viewer_ids
    assert private["id"] not in viewer_ids
    assert as_viewer.get(f"/scenarios/{private['id']}").status_code == 404
    # Another analyst sees shared, cannot edit, run or delete it.
    other = login(app, "analyst2")
    assert other.get(f"/scenarios/{shared['id']}").json()["can_edit"] is False
    assert other.put(f"/scenarios/{shared['id']}", json=CLOSE_E02).status_code == 403
    assert other.post("/runs", json={"scenario_id": shared["id"]}).status_code == 403
    assert other.delete(f"/scenarios/{shared['id']}").status_code == 403
    assert as_viewer.post("/runs", json={"scenario_id": shared["id"]}).status_code == 403
    # Admin sees and may edit everything.
    assert as_admin.get(f"/scenarios/{private['id']}").json()["can_edit"] is True


def test_admin_adds_a_user_who_gets_a_welcome_email(as_admin: Any, app: Any) -> None:
    box = outbox(app)
    new = {"email": "New.Viewer@example.invalid", "name": "New Viewer", "role": "viewer"}
    created = as_admin.post("/users", json={**new, "language": "el"})
    assert created.status_code == 201
    assert created.json()["email"] == "new.viewer@example.invalid"
    welcome = box.last_to("new.viewer@example.invalid")
    assert welcome.subject == "Καλώς ήρθατε στο SN Kintsugi"
    assert welcome.body.startswith("Γεια σας New Viewer,")
    assert as_admin.post("/users", json=new).status_code == 409
    bad = as_admin.post("/users", json={**new, "email": "no-at-sign"})
    assert (bad.status_code, bad.json()["detail"]) == (422, "not a valid e-mail address")
    client = TestClient(app)
    code = code_in(welcome.body)
    signed = client.post("/auth/code", json={"email": "new.viewer@example.invalid", "code": code})
    assert (signed.status_code, signed.json()["role"]) == (200, "viewer")


def test_blocking_ends_sessions_and_sign_in(as_admin: Any, app: Any, users: Any) -> None:
    viewer = login(app, "viewer")
    box = outbox(app)
    blocked = as_admin.patch(f"/users/{users['viewer']}", json={"active": False})
    assert blocked.json()["active"] is False
    assert viewer.get("/auth/me").status_code == 401  # their session ended
    before = len(box.sent)
    _ask(TestClient(app), email_of("viewer"))
    assert len(box.sent) == before  # no sign-in email while blocked
    assert as_admin.patch(f"/users/{users['viewer']}", json={"active": True}).status_code == 200
    assert login(app, "viewer").get("/auth/me").status_code == 200


def test_admin_changes_address_name_and_role(as_admin: Any, app: Any, users: Any) -> None:
    viewer = login(app, "viewer")
    changed = as_admin.patch(
        f"/users/{users['viewer']}",
        json={"email": "Viewer.New@example.invalid", "name": "Vera", "role": "analyst"},
    ).json()
    assert (changed["email"], changed["name"], changed["role"]) == (
        "viewer.new@example.invalid",
        "Vera",
        "analyst",
    )
    assert viewer.get("/auth/me").status_code == 401  # a new address ends the sessions
    taken = as_admin.patch(f"/users/{users['viewer']}", json={"email": email_of("analyst")})
    assert taken.status_code == 409
    me = as_admin.get("/auth/me").json()["id"]
    assert as_admin.patch(f"/users/{me}", json={"role": "viewer"}).status_code == 409
    assert as_admin.patch(f"/users/{me}", json={"active": False}).status_code == 409


def test_users_change_their_own_name_and_language_only(as_viewer: Any) -> None:
    changed = as_viewer.patch("/auth/me", json={"name": " Βίκυ ", "language": "el"})
    assert (changed.json()["name"], changed.json()["language"]) == ("Βίκυ", "el")
    for field, value in (("role", "admin"), ("email", "x@example.invalid"), ("active", True)):
        assert as_viewer.patch("/auth/me", json={field: value}).status_code == 422
    assert as_viewer.get("/auth/me").json()["role"] == "viewer"


def test_the_users_language_is_the_language_of_their_emails(as_viewer: Any, app: Any) -> None:
    as_viewer.patch("/auth/me", json={"language": "el"})
    _ask(TestClient(app), email_of("viewer"), language="en")
    assert outbox(app).last_to(email_of("viewer")).subject == "Σύνδεση στο SN Kintsugi"
    _ask(TestClient(app), email_of("analyst"), language="el")  # no language set: the request's
    assert outbox(app).last_to(email_of("analyst")).subject == "Σύνδεση στο SN Kintsugi"


def test_demo_users_only_in_development(settings, db) -> None:  # type: ignore[no-untyped-def]
    assert settings.app_env == "test"
    assert seed_demo_users(settings) == 1


def test_create_admin_and_login_link_commands(
    settings: Any, app: Any, monkeypatch: Any, capsys: Any
) -> None:
    from solidaritynode_backend import cli

    answers = iter(["Root@Example.invalid", "Root Admin"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "check_role", lambda *_: None)
    assert cli.main(["create-admin"]) == 0
    assert "<root@example.invalid> created" in capsys.readouterr().out
    assert cli.main(["login-link", "root@example.invalid"]) == 0
    printed = capsys.readouterr().out
    assert outbox(app).sent == []  # nothing was e-mailed
    client = TestClient(app)
    signed = client.post("/auth/link", json={"token": link_token_in(printed)})
    assert (signed.status_code, signed.json()["role"]) == (200, "admin")
    assert cli.main(["login-link", "nobody@example.invalid"]) == 1
