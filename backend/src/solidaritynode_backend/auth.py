"""Authentication and roles (ADR 0015, ADR 0023).

Users sign in **by email, without a password** (ADR 0023): they ask for a sign-in email and
receive one message with a **link** and a **6-digit code**. Either works once and expires after
:data:`SIGN_IN_MINUTES`; asking again replaces both. Only SHA-256 hashes of the link token and of
the code are stored (table ``sign_in_tokens``). A successful sign-in starts a session: an opaque
token in an HttpOnly, SameSite=Strict cookie, with only its SHA-256 in the database. Routers
depend on :class:`IdentityProvider`, so an external identity provider (for example OpenID
Connect, #39) can replace :class:`LocalIdentityProvider` without touching them.

Roles: ``viewer`` sees shared scenarios and results; ``analyst`` also creates, edits, runs and
shares their own scenarios; ``admin`` also manages users and imports data packages. A blocked
user (``active`` false) cannot sign in, and blocking ends their sessions.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Protocol

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from solidaritynode_backend.config import Settings, get_settings
from solidaritynode_backend.db import get_session
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import Session, SignInToken, User

__all__ = [
    "COOKIE_NAME",
    "LANGUAGES",
    "ROLES",
    "SIGN_IN_MINUTES",
    "CurrentUser",
    "IdentityProvider",
    "LocalIdentityProvider",
    "Principal",
    "Role",
    "UserExistsError",
    "create_user",
    "end_sessions",
    "ensure_not_last_admin",
    "get_identity_provider",
    "issue_sign_in",
    "may_send_sign_in",
    "normalise_email",
    "require_role",
]

Role = Literal["admin", "analyst", "viewer"]
ROLES: tuple[Role, ...] = ("admin", "analyst", "viewer")
LANGUAGES = ("en", "el")
COOKIE_NAME = "sn_session"
#: How long a sign-in link and code stay valid (ADR 0023).
SIGN_IN_MINUTES = 15
_HOUR = timedelta(hours=1)

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class UserExistsError(ValueError):
    """Another user already has this email address."""


def normalise_email(email: str) -> str:
    """Return ``email`` trimmed and in lower case.

    Raises:
        ValueError: If it does not look like an email address.
    """
    value = email.strip().lower()
    if len(value) > 254 or not _EMAIL.match(value):
        raise ValueError(msg("error.bad_email"))
    return value


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _code_hash(user_id: int, code: str) -> str:
    return _hash(f"{user_id}:{code}")


@dataclass(frozen=True, slots=True)
class Principal:
    """The authenticated user of a request."""

    id: int
    name: str
    role: Role

    @property
    def is_admin(self) -> bool:
        """Return whether the user is an administrator."""
        return self.role == "admin"

    @property
    def can_edit(self) -> bool:
        """Return whether the user may create and run scenarios (analyst or admin)."""
        return self.role in ("admin", "analyst")


def _principal(user: User) -> Principal:
    return Principal(user.id, user.name, user.role)  # type: ignore[arg-type]


def issue_sign_in(db: DbSession, user: User) -> tuple[str, str]:
    """Create a new sign-in link token and code for ``user``, replacing any earlier pair.

    Returns:
        ``(link token, 6-digit code)``; only their hashes are stored (caller commits).
    """
    token = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=SIGN_IN_MINUTES)
    row = db.get(SignInToken, user.id)
    if row is None:
        db.add(
            SignInToken(
                user_id=user.id,
                link_hash=_hash(token),
                code_hash=_code_hash(user.id, code),
                expires_at=expires,
                created_at=now,
                sends=1,
                first_sent_at=now,
            )
        )
    else:
        row.link_hash = _hash(token)
        row.code_hash = _code_hash(user.id, code)
        row.expires_at = expires
        row.created_at = now
        if row.first_sent_at > now - _HOUR:
            row.sends += 1
        else:
            row.sends, row.first_sent_at = 1, now
    db.flush()
    return token, code


def may_send_sign_in(db: DbSession, user: User, resend_seconds: float, max_per_hour: int) -> bool:
    """Return whether a new sign-in email may go to ``user`` (ADR 0023, amendment).

    Not within ``resend_seconds`` of the last one, and at most ``max_per_hour`` within an hour.
    When it may not, the caller sends nothing and the code already sent stays valid, so asking
    again repeatedly can neither flood the inbox nor keep replacing the user's code.
    """
    row = db.get(SignInToken, user.id, with_for_update=True)
    if row is None:
        return True
    now = datetime.now(UTC)
    if now - row.created_at < timedelta(seconds=resend_seconds):
        return False
    return not (row.first_sent_at > now - _HOUR and row.sends >= max_per_hour)


def end_sessions(db: DbSession, user_id: int) -> None:
    """End every session and drop the pending sign-in of ``user_id`` (caller commits)."""
    db.execute(delete(Session).where(Session.user_id == user_id))
    db.execute(delete(SignInToken).where(SignInToken.user_id == user_id))


class IdentityProvider(Protocol):
    """Resolve who is calling, and start or end a session (ADR 0015, ADR 0023)."""

    def sign_in_with_code(
        self, db: DbSession, email: str, code: str
    ) -> tuple[Principal, str] | None:
        """Check a code; return the principal and a session token, or ``None``."""
        ...

    def sign_in_with_link(self, db: DbSession, token: str) -> tuple[Principal, str] | None:
        """Check a link token; return the principal and a session token, or ``None``."""
        ...

    def logout(self, db: DbSession, token: str) -> None:
        """End the session of ``token``."""
        ...

    def resolve(self, db: DbSession, token: str | None) -> Principal | None:
        """Return the principal of a session token, or ``None``."""
        ...


class LocalIdentityProvider:
    """Sign-in by email link or code, with server-side sessions."""

    def __init__(self, session_hours: float) -> None:
        """Configure the session lifetime."""
        self._lifetime = timedelta(hours=session_hours)

    def sign_in_with_code(
        self, db: DbSession, email: str, code: str
    ) -> tuple[Principal, str] | None:
        """Check ``code`` for the active user of ``email``; on success use up link and code."""
        try:
            address = normalise_email(email)
        except ValueError:
            return None
        user = db.scalar(select(User).where(User.email == address, User.active))
        row = db.get(SignInToken, user.id, with_for_update=True) if user else None
        now = datetime.now(UTC)
        expected = row.code_hash if row is not None and row.expires_at > now else _hash("none")
        given = _code_hash(user.id if user else 0, code.strip())
        if user is None or row is None or not hmac.compare_digest(expected, given):
            return None
        return self._start(db, user)

    def sign_in_with_link(self, db: DbSession, token: str) -> tuple[Principal, str] | None:
        """Check a link ``token``; on success use up link and code."""
        row = db.scalar(
            select(SignInToken).where(SignInToken.link_hash == _hash(token)).with_for_update()
        )
        if row is None or row.expires_at <= datetime.now(UTC):
            return None
        user = db.get(User, row.user_id)
        if user is None or not user.active:
            return None
        return self._start(db, user)

    def _start(self, db: DbSession, user: User) -> tuple[Principal, str]:
        """Use up the pending sign-in of ``user`` and create a session (caller commits)."""
        db.execute(delete(SignInToken).where(SignInToken.user_id == user.id))
        token = secrets.token_urlsafe(32)
        now = datetime.now(UTC)
        db.add(Session(token_hash=_hash(token), user_id=user.id, expires_at=now + self._lifetime))
        db.execute(delete(Session).where(Session.expires_at < now))
        # Expired sign-ins go, once their hour of send counting is over.
        db.execute(
            delete(SignInToken).where(
                SignInToken.expires_at < now, SignInToken.first_sent_at < now - _HOUR
            )
        )
        db.flush()
        return _principal(user), token

    def logout(self, db: DbSession, token: str) -> None:
        """Delete the session."""
        db.execute(delete(Session).where(Session.token_hash == _hash(token)))
        db.commit()

    def resolve(self, db: DbSession, token: str | None) -> Principal | None:
        """Return the active user of a valid, unexpired session."""
        if not token:
            return None
        row = db.execute(
            select(User)
            .join(Session, Session.user_id == User.id)
            .where(Session.token_hash == _hash(token))
            .where(Session.expires_at > datetime.now(UTC))
            .where(User.active)
        ).scalar_one_or_none()
        return _principal(row) if row else None


def get_identity_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdentityProvider:
    """Return the configured identity provider (only ``local``: sign-in by email)."""
    return LocalIdentityProvider(settings.session_hours)


def current_user(
    request: Request,
    db: Annotated[DbSession, Depends(get_session)],
    idp: Annotated[IdentityProvider, Depends(get_identity_provider)],
) -> Principal:
    """FastAPI dependency: the logged-in user, or 401."""
    principal = idp.resolve(db, request.cookies.get(COOKIE_NAME))
    if principal is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, msg("error.login_required"))
    return principal


CurrentUser = Annotated[Principal, Depends(current_user)]


def require_role(*roles: Role) -> Callable[[Principal], Principal]:
    """Return a dependency that allows only ``roles`` (403 otherwise)."""

    def check(user: CurrentUser) -> Principal:
        if user.role not in roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, msg("error.requires_role", roles=" or ".join(roles))
            )
        return user

    return check


def create_user(
    db: DbSession, email: str, name: str, role: Role, language: str | None = None
) -> User:
    """Create an active user (caller commits).

    Raises:
        UserExistsError: If another user has the email address.
        ValueError: On an unknown role or language, a bad email address, or an empty name.
    """
    if role not in ROLES:
        raise ValueError(msg("error.unknown_role", role=role))
    if language is not None and language not in LANGUAGES:
        raise ValueError(msg("error.unknown_language", language=language))
    address = normalise_email(email)
    clean = name.strip()
    if not 1 <= len(clean) <= 100:
        raise ValueError(msg("error.bad_name"))
    if db.scalar(select(User.id).where(User.email == address)) is not None:
        raise UserExistsError(msg("error.user_exists", email=address))
    user = User(email=address, name=clean, role=role, active=True, language=language)
    db.add(user)
    db.flush()
    return user


def ensure_not_last_admin(
    db: DbSession, user: User, new_role: Role | None, new_active: bool | None
) -> None:
    """Refuse a change that would leave no active administrator (ADR 0015).

    The active admin rows are locked (``FOR UPDATE``) until the caller commits, so two admins
    demoting each other at the same time cannot both succeed.

    Raises:
        ValueError: If ``user`` is the last active admin and would be demoted or disabled.
    """
    demoted = new_role is not None and new_role != "admin"
    disabled = new_active is False
    if user.role != "admin" or not user.active or not (demoted or disabled):
        return
    admins = db.scalars(
        select(User.id).where(User.role == "admin", User.active).with_for_update()
    ).all()
    if not set(admins) - {user.id}:
        raise ValueError(msg("error.last_admin"))
