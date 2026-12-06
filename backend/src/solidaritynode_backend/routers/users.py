"""User management (admin only; ADR 0015, ADR 0023)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from solidaritynode_backend.auth import (
    Principal,
    UserExistsError,
    create_user,
    end_sessions,
    ensure_not_last_admin,
    normalise_email,
    require_role,
)
from solidaritynode_backend.config import Settings, get_settings
from solidaritynode_backend.db import get_session
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import User
from solidaritynode_backend.routers.auth import send_sign_in, user_out
from solidaritynode_backend.schemas.api import UserIn, UserOut, UserPatch
from solidaritynode_backend.services.mail import Mailer, get_mailer

router = APIRouter(prefix="/users", tags=["users"])

Db = Annotated[DbSession, Depends(get_session)]
Admin = Annotated[Principal, Depends(require_role("admin"))]
Config = Annotated[Settings, Depends(get_settings)]
MailerDep = Annotated[Mailer, Depends(get_mailer)]


@router.get("", response_model=list[UserOut])
def list_users(_: Admin, db: Db) -> list[UserOut]:
    """List all users (email addresses are shown to administrators only)."""
    return [user_out(u) for u in db.scalars(select(User).order_by(User.name, User.id))]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def add_user(
    body: UserIn,
    _: Admin,
    db: Db,
    settings: Config,
    mailer: MailerDep,
    background: BackgroundTasks,
) -> UserOut:
    """Add a user and send a welcome email with a sign-in link and code (ADR 0023)."""
    try:
        user = create_user(db, body.email, body.name, body.role, body.language)
    except UserExistsError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    send_sign_in(db, user, settings, mailer, background, welcome=True)
    db.commit()
    return user_out(user)


@router.patch("/{user_id}", response_model=UserOut)
def change_user(user_id: int, body: UserPatch, admin: Admin, db: Db) -> UserOut:
    """Change a user's role, block or unblock them, or change their address, name or language.

    Blocking (``active: false``) ends the user's sessions and pending sign-in; so does a new
    address. Admins cannot demote or block themselves, and the last active admin can never be
    demoted or blocked (409). A user without an address cannot be unblocked (409).
    """
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, msg("error.user_not_found"))
    if user.id == admin.id and (body.active is False or (body.role and body.role != "admin")):
        raise HTTPException(status.HTTP_409_CONFLICT, msg("error.self_demote"))
    try:
        ensure_not_last_admin(db, user, body.role, body.active)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    if body.email is not None:
        try:
            address = normalise_email(body.email)
        except ValueError as exc:
            db.rollback()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
        if address != user.email:
            taken = db.scalar(select(User.id).where(User.email == address, User.id != user.id))
            if taken is not None:
                db.rollback()
                raise HTTPException(
                    status.HTTP_409_CONFLICT, msg("error.user_exists", email=address)
                )
            user.email = address
            end_sessions(db, user.id)
    if body.name is not None:
        if not body.name.strip():
            db.rollback()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, msg("error.bad_name"))
        user.name = body.name.strip()
    if body.language is not None:
        user.language = body.language
    if body.role is not None:
        user.role = body.role
    if body.active is not None:
        if body.active and user.email is None:
            db.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, msg("error.email_required"))
        user.active = body.active
        if not body.active:
            end_sessions(db, user.id)
    db.commit()
    return user_out(user)
