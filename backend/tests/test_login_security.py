"""Sign-in throttling, Secure cookie in production and last admin (ADR 0015, ADR 0023).

Wrong sign-in codes are throttled as passwords were. A wrong code is tried before any code is
issued for that user, so it can never match by chance.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from solidaritynode_backend.auth import ensure_not_last_admin
from solidaritynode_backend.orm import User
from tests.conftest import code_in, email_of, login, outbox

WRONG = "000000"


def _app(settings: Any, **limits: Any) -> Any:
    from solidaritynode_backend.config import get_settings
    from solidaritynode_backend.main import create_app

    configured = settings.model_copy(update=limits)
    app = create_app(configured)
    app.dependency_overrides[get_settings] = lambda: configured
    outbox(app)
    return app


def _code(client: TestClient, name: str) -> str:
    """Ask for a sign-in email for ``name`` and return its code."""
    assert client.post("/auth/request", json={"email": email_of(name)}).status_code == 202
    return code_in(outbox(client.app).last_to(email_of(name)).body)


def _try(client: TestClient, name: str, code: str, **headers: str) -> Any:
    return client.post(
        "/auth/code", json={"email": email_of(name), "code": code}, headers=headers or None
    )


def _right(client: TestClient, name: str, **headers: str) -> Any:
    """Sign in as ``name`` with the code of a fresh sign-in email."""
    return _try(client, name, _code(client, name), **headers)


# --- 1. Throttling -------------------------------------------------------------------------------


def test_account_is_locked_after_repeated_failures_with_generic_messages(
    settings: Any, users: Any
) -> None:
    app = _app(settings, login_max_failures_account=3, login_delay_base_s=0)
    client = TestClient(app)
    for _ in range(3):
        wrong = _try(client, "analyst", WRONG)
        assert (wrong.status_code, wrong.json()["detail"]) == (401, "wrong or expired code")
    locked = _right(client, "analyst")  # even the right code
    assert locked.status_code == 429
    assert locked.json()["detail"] == "too many failed sign-in attempts; try again later"
    assert int(locked.headers["Retry-After"]) > 0
    # An unknown address behaves exactly the same: same messages, same lock.
    for _ in range(3):
        unknown = _try(client, "nobody-here", WRONG)
        assert (unknown.status_code, unknown.json()["detail"]) == (401, wrong.json()["detail"])
    assert _try(client, "nobody-here", "123456").json()["detail"] == locked.json()["detail"]
    # Another account from the same address is not affected (address limit not reached).
    assert _right(client, "viewer").status_code == 200


def test_client_address_is_locked_across_accounts(settings: Any, users: Any) -> None:
    app = _app(
        settings, login_max_failures_account=100, login_max_failures_address=4, login_delay_base_s=0
    )
    client = TestClient(app)
    for name in ("a1", "a2", "a3", "a4"):
        assert _try(client, name, WRONG).status_code == 401
    assert _right(client, "admin").status_code == 429


def test_increasing_delay_between_failures(settings: Any, users: Any, engine: Any) -> None:
    app = _app(settings, login_delay_base_s=10, login_delay_max_s=25)
    client = TestClient(app)
    assert _try(client, "analyst", WRONG).status_code == 401
    delayed = _right(client, "analyst")  # a right code waits too
    assert delayed.status_code == 429
    assert 1 <= int(delayed.headers["Retry-After"]) <= 10
    with engine.begin() as conn:  # the delay has passed
        conn.execute(text("UPDATE login_throttle SET next_allowed_at = now() - interval '1 s'"))
    assert _try(client, "analyst", "999999").status_code == 401  # pending code is another one
    with engine.connect() as conn:
        waits = conn.execute(
            text(
                "SELECT extract(epoch FROM next_allowed_at - last_failure_at) FROM login_throttle "
                "WHERE kind <> 'request'"
            )
        ).scalars()
        assert sorted(round(float(w)) for w in waits) == [0, 20]  # account 10 × 2; address none
    with engine.begin() as conn:
        conn.execute(text("UPDATE login_throttle SET next_allowed_at = now() - interval '1 s'"))
    assert _right(client, "analyst").status_code == 200
    with engine.connect() as conn:  # success forgets the failures
        failures = "SELECT count(*) FROM login_throttle WHERE kind <> 'request'"
        assert conn.execute(text(failures)).scalar_one() == 0


def test_one_users_typo_does_not_delay_others_at_the_same_address(
    settings: Any, users: Any
) -> None:
    app = _app(settings, login_delay_base_s=10, login_max_failures_address=6)
    client = TestClient(app)
    assert _try(client, "analyst", WRONG).status_code == 401
    assert _right(client, "viewer").status_code == 200  # no address delay
    for name in ("b1", "b2"):  # address failures 1 to 3 (the viewer's success reset it)
        assert _try(client, name, WRONG).status_code == 401
    assert _try(client, "b3", WRONG).status_code == 401  # 3rd: delay starts (6 / 2)
    assert _right(client, "admin").status_code == 429  # address delayed now


def test_lock_expires(settings: Any, users: Any, engine: Any) -> None:
    app = _app(settings, login_max_failures_account=2, login_delay_base_s=0)
    client = TestClient(app)
    for _ in range(2):
        _try(client, "analyst", WRONG)
    assert _right(client, "analyst").status_code == 429
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE login_throttle SET locked_until = now() - interval '1 s', "
                "last_failure_at = now() - interval '1 hour'"
            )
        )
    assert _right(client, "analyst").status_code == 200


def test_attempted_addresses_are_stored_only_as_hashes(
    settings: Any, users: Any, engine: Any
) -> None:
    client = TestClient(_app(settings))
    _try(client, "typo-Secret-Name", WRONG)
    with engine.connect() as conn:
        stored = " ".join(
            str(v) for row in conn.execute(text("SELECT * FROM login_throttle")) for v in row
        )
    assert "typo" not in stored.lower()
    assert "testclient" not in stored


NGINX = ("10.89.0.6", 40000)  # the bundled proxy on the compose network


def _via_proxy(app: Any) -> TestClient:
    return TestClient(app, client=NGINX)


def _proxied(client: TestClient, name: str, code: str | None, browser: str) -> Any:
    """Try ``code`` for ``name`` through the proxy (``None``: the code of a fresh email)."""
    headers = {"X-Real-IP": browser, "X-Forwarded-For": browser}
    if code is None:
        return _right(client, name, **headers)
    return _try(client, name, code, **headers)


@pytest.mark.parametrize(
    ("peer", "real_ip", "forwarded", "expected"),
    [
        ("203.0.113.9", "198.51.100.1", None, "203.0.113.9"),  # direct client: headers ignored
        ("10.89.0.6", "198.51.100.1", None, "198.51.100.1"),  # trusted proxy: X-Real-IP
        ("10.89.0.6", None, "198.51.100.7, 10.0.0.3", "198.51.100.7"),  # nearest untrusted hop
        ("10.89.0.6", "10.89.0.6", None, None),  # proxy reports itself: unknown (rootless Podman)
        ("10.89.0.6", None, None, None),  # trusted proxy without headers: unknown
        ("10.89.0.6", "not-an-address", None, None),
        (None, None, None, None),
    ],
)
def test_client_address_only_from_trusted_proxies(
    peer: str | None, real_ip: str | None, forwarded: str | None, expected: str | None
) -> None:
    from solidaritynode_backend.config import Settings
    from solidaritynode_backend.services.throttle import client_address

    trusted = Settings().trusted_networks()
    assert client_address(peer, real_ip, forwarded, trusted) == expected


def test_step_4a_through_a_proxy_that_hides_client_addresses(settings: Any, users: Any) -> None:
    """UAT 4a behind rootless Podman: nginx reports its own address for every browser.

    Counting that address would lock out everyone; it is treated as unknown, so a wrong address
    tried six times never blocks another user, even with a tiny address limit.
    """
    app = _app(settings, login_max_failures_account=5, login_max_failures_address=2)
    client = _via_proxy(app)
    answers = [_proxied(client, "uat-nobody", WRONG, NGINX[0]) for _ in range(6)]
    assert [a.status_code for a in answers] == [401] * 5 + [429]
    assert _proxied(client, "analyst", None, NGINX[0]).status_code == 200


def test_proxy_forwarded_addresses_are_throttled_separately(settings: Any, users: Any) -> None:
    app = _app(settings, login_max_failures_account=100, login_max_failures_address=3)
    client = _via_proxy(app)
    for name in ("c1", "c2", "c3"):
        assert _proxied(client, name, WRONG, "198.51.100.1").status_code == 401
    assert _proxied(client, "admin", None, "198.51.100.1").status_code == 429
    # Another browser behind the same proxy is not affected.
    assert _proxied(client, "admin", None, "198.51.100.2").status_code == 200


def test_client_cannot_spoof_its_address(settings: Any, users: Any) -> None:
    """A client that is not a trusted proxy cannot pick a fresh address per attempt."""
    app = _app(settings, login_max_failures_account=100, login_max_failures_address=2)
    client = TestClient(app, client=("203.0.113.9", 5000))
    for i in range(2):
        assert _proxied(client, f"d{i}", WRONG, f"198.51.100.{i}").status_code == 401
    assert _proxied(client, "admin", None, "198.51.100.99").status_code == 429


def test_refused_attempts_do_not_extend_the_lock(settings: Any, users: Any, engine: Any) -> None:
    app = _app(settings, login_max_failures_account=2, login_delay_base_s=0)
    client = TestClient(app)
    for _ in range(2):
        _try(client, "analyst", WRONG)
    query = text("SELECT kind, failures, locked_until, next_allowed_at FROM login_throttle")
    with engine.connect() as conn:
        before = sorted(conn.execute(query).all())
    for _ in range(5):  # refused while locked: neither counted nor extending the lock
        assert _try(client, "analyst", WRONG).status_code == 429
    with engine.connect() as conn:
        assert sorted(conn.execute(query).all()) == before
    account = next(row for row in before if row.kind == "account")
    minutes = (account.locked_until - account.next_allowed_at).total_seconds() / 60
    assert round(minutes) == settings.login_lock_minutes  # the stated 15 minutes


def test_clear_login_locks_command(
    settings: Any, users: Any, engine: Any, monkeypatch: Any, capsys: Any
) -> None:
    from solidaritynode_backend import cli

    app = _app(settings, login_max_failures_account=1)
    client = TestClient(app)
    _try(client, "analyst", WRONG)
    _try(client, "viewer", WRONG)
    assert _right(client, "analyst").status_code == 429
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "check_role", lambda *_: None)
    assert cli.main(["clear-login-locks", "--email", "Analyst@example.invalid"]) == 0
    assert "Cleared 1 " in capsys.readouterr().out
    assert _right(client, "viewer").status_code == 429  # still locked
    assert cli.main(["clear-login-locks", "--all"]) == 0
    assert _right(client, "viewer").status_code == 200
    assert _right(client, "analyst").status_code == 200


# --- 1b. Sending limits of sign-in e-mails (ADR 0023, amendment) ------------------------------


def _ask(client: TestClient, name: str, **headers: str) -> Any:
    return client.post("/auth/request", json={"email": email_of(name)}, headers=headers or None)


def test_no_new_email_within_the_resend_time_and_the_sent_code_stays_valid(
    settings: Any, users: Any, engine: Any
) -> None:
    app = _app(settings, sign_in_resend_seconds=60)
    client = TestClient(app)
    box = outbox(app)
    first = _ask(client, "analyst")
    assert first.json()["resend_seconds"] == 60
    code = code_in(box.last_to(email_of("analyst")).body)
    again = _ask(client, "analyst")
    assert again.json() == first.json()  # the same answer
    assert len(box.sent) == 1  # nothing sent
    with engine.begin() as conn:  # the minute has passed
        conn.execute(text("UPDATE sign_in_tokens SET created_at = now() - interval '61 seconds'"))
    _ask(client, "analyst")
    assert len(box.sent) == 2
    assert _try(client, "analyst", code).status_code in (401, 200)  # replaced, unless equal
    fresh = code_in(box.last_to(email_of("analyst")).body)
    if fresh != code:
        assert _try(TestClient(app), "analyst", code).status_code == 401


def test_the_kept_code_signs_in_while_requests_are_held_back(settings: Any, users: Any) -> None:
    app = _app(settings, sign_in_resend_seconds=60)
    client = TestClient(app)
    box = outbox(app)
    _ask(client, "viewer")
    code = code_in(box.last_to(email_of("viewer")).body)
    for _ in range(5):  # someone keeps asking
        _ask(TestClient(app), "viewer")
    assert len(box.sent) == 1
    assert _try(client, "viewer", code).status_code == 200  # the user still signs in
    _ask(client, "viewer")  # a successful sign-in ends the wait
    assert len(box.sent) == 2


def test_at_most_max_per_hour_emails_to_one_address(settings: Any, users: Any, engine: Any) -> None:
    app = _app(settings, sign_in_resend_seconds=0, sign_in_max_per_hour=3)
    client = TestClient(app)
    box = outbox(app)
    for _ in range(5):
        assert _ask(client, "analyst").status_code == 202
    assert len(box.sent) == 3
    with engine.begin() as conn:  # the hour has passed
        conn.execute(
            text("UPDATE sign_in_tokens SET first_sent_at = now() - interval '61 minutes'")
        )
    _ask(client, "analyst")
    assert len(box.sent) == 4


def test_a_client_address_asking_too_often_is_refused_for_every_email(
    settings: Any, users: Any
) -> None:
    app = _app(settings, sign_in_max_requests_address=3)
    client = TestClient(app, client=("203.0.113.9", 5000))
    for name in ("nobody-1", "analyst", "nobody-2"):
        assert _ask(client, name).status_code == 202
    refused = _ask(client, "viewer")
    assert refused.status_code == 429
    assert refused.json() == {
        "detail": "too many requests for sign-in e-mails from this network address; try again later"
    }
    assert 1 <= int(refused.headers["Retry-After"]) <= 600
    other = TestClient(app, client=("203.0.113.10", 5000))
    assert _ask(other, "viewer").status_code == 202  # another address is not affected


def test_unknown_client_addresses_are_not_limited_per_address(settings: Any, users: Any) -> None:
    """Behind rootless Podman nginx reports its own address: only per-e-mail limits apply."""
    app = _app(settings, sign_in_max_requests_address=2)
    client = _via_proxy(app)
    headers = {"X-Real-IP": NGINX[0], "X-Forwarded-For": NGINX[0]}
    assert [_ask(client, f"n{i}", **headers).status_code for i in range(5)] == [202] * 5


# --- 2. Secure cookie in production -----------------------------------------------------------


def test_session_cookie_is_secure_in_production(settings: Any, users: Any) -> None:
    app = _app(settings, app_env="production", session_cookie_secure=False)
    response = _right(TestClient(app), "analyst")
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    plain = _right(TestClient(_app(settings)), "viewer")
    assert "Secure" not in plain.headers["set-cookie"]  # development over http


# --- 3. Last active admin ---------------------------------------------------------------------


def test_last_active_admin_cannot_be_disabled_or_demoted(db: Session, users: Any) -> None:
    admin = db.get(User, users["admin"])
    assert admin is not None
    with pytest.raises(ValueError, match="last active administrator"):
        ensure_not_last_admin(db, admin, None, False)
    with pytest.raises(ValueError, match="last active administrator"):
        ensure_not_last_admin(db, admin, "analyst", None)
    ensure_not_last_admin(db, admin, "admin", True)  # no change of role or status
    db.rollback()
    second = db.get(User, users["analyst2"])
    assert second is not None
    second.role = "admin"
    db.commit()
    ensure_not_last_admin(db, admin, "viewer", None)  # another active admin exists
    db.rollback()
    second.active = False
    db.commit()
    with pytest.raises(ValueError, match="last active administrator"):
        ensure_not_last_admin(db, admin, None, False)  # the other admin is disabled


def test_admins_api_keeps_one_active_admin(app: Any, users: Any) -> None:
    client = login(app, "admin")
    me = client.get("/auth/me").json()
    response = client.patch(f"/users/{me['id']}", json={"role": "viewer"})
    assert response.status_code == 409
    other = client.post(
        "/users", json={"email": "admin-two@example.invalid", "name": "Admin two", "role": "admin"}
    ).json()
    assert client.patch(f"/users/{other['id']}", json={"active": False}).status_code == 200
