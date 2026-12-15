"""Sign-in by email, logout, the current user's profile and public configuration (ADR 0023)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from solidaritynode_core.model import get_registry
from solidaritynode_core.validation import DIAGNOSTIC_LABEL
from sqlalchemy import select
from sqlalchemy.orm import Session

import solidaritynode_backend
from solidaritynode_backend.auth import (
    COOKIE_NAME,
    SIGN_IN_MINUTES,
    CurrentUser,
    IdentityProvider,
    Principal,
    get_identity_provider,
    issue_sign_in,
    may_send_sign_in,
    normalise_email,
)
from solidaritynode_backend.config import Settings, get_settings
from solidaritynode_backend.db import get_session
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import User
from solidaritynode_backend.schemas.api import (
    AppConfigOut,
    ProfilePatch,
    SignInCodeIn,
    SignInLinkIn,
    SignInRequestIn,
    SignInSentOut,
    UserOut,
)
from solidaritynode_backend.services.mail import Mailer, get_mailer, sign_in_mail
from solidaritynode_backend.services.runs import BASELINE_MODEL_ID
from solidaritynode_backend.services.throttle import Throttle, client_address, throttle_keys

TOO_MANY = msg("error.too_many_attempts")

router = APIRouter(tags=["auth"])

Db = Annotated[Session, Depends(get_session)]
Idp = Annotated[IdentityProvider, Depends(get_identity_provider)]
Config = Annotated[Settings, Depends(get_settings)]
MailerDep = Annotated[Mailer, Depends(get_mailer)]


def _responses(unauthorised: str) -> dict[int | str, dict[str, Any]]:
    """OpenAPI descriptions of the 401 and 429 answers of a sign-in endpoint."""
    return {
        status.HTTP_401_UNAUTHORIZED: {"description": unauthorised},
        status.HTTP_429_TOO_MANY_REQUESTS: {
            "description": "Too many failed attempts for this address or client address"
        },
    }


def user_out(user: User) -> UserOut:
    """Return the API view of ``user``."""
    return UserOut(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        active=user.active,
        language=user.language,
    )


def send_sign_in(
    db: Session,
    user: User,
    settings: Settings,
    mailer: Mailer,
    background: BackgroundTasks,
    *,
    welcome: bool,
    language: str | None = None,
) -> None:
    """Issue a new link and code for ``user`` and send them after the response (caller commits).

    The email goes out after the answer, so the answer takes as long for an unknown address as
    for a registered one.
    """
    assert user.email is not None
    token, code = issue_sign_in(db, user)
    mail = sign_in_mail(
        to=user.email,
        name=user.name,
        link=f"{settings.sign_in_url()}#{token}",
        code=code,
        minutes=SIGN_IN_MINUTES,
        language=user.language or language,
        welcome=welcome,
        public_url=settings.public_url,
    )
    background.add_task(mailer.send, mail)


@router.get("/config", response_model=AppConfigOut)
def app_config(settings: Config) -> AppConfigOut:
    """Public configuration: deployment mode, basemap, build, model of new runs and user guide."""
    model = get_registry().get(BASELINE_MODEL_ID)
    # Scenario runs use the same model since #78 (a diagnostic companion gives travel times).
    scenario_model = get_registry().get(BASELINE_MODEL_ID)
    return AppConfigOut(
        model_id=model.id,
        model_version=model.version,
        model_diagnostic=model.diagnostic,
        scenario_model_id=scenario_model.id,
        scenario_model_version=scenario_model.version,
        scenario_model_diagnostic=scenario_model.diagnostic,
        docs_url=settings.docs_url(solidaritynode_backend.__version__),
        deployment_mode=settings.deployment_mode,
        basemap=settings.basemap,
        app_env=settings.app_env,
        version=solidaritynode_backend.__version__,
        git_commit=settings.git_commit,
        diagnostic_label=DIAGNOSTIC_LABEL,
    )


@router.post(
    "/auth/request",
    response_model=SignInSentOut,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        status.HTTP_429_TOO_MANY_REQUESTS: {
            "description": "Too many sign-in e-mail requests from this client address"
        }
    },
)
def request_sign_in(
    body: SignInRequestIn,
    request: Request,
    db: Db,
    settings: Config,
    mailer: MailerDep,
    background: BackgroundTasks,
) -> SignInSentOut:
    """Send a sign-in email with a link and a code to an active user (ADR 0023).

    The answer is the same whether or not the address is registered or blocked, so nobody learns
    which addresses exist. Asking again replaces the earlier link and code, within the sending
    limits (ADR 0023, amendment): no new email within ``sign_in_resend_seconds`` of the last
    one, at most ``sign_in_max_per_hour`` an hour; otherwise nothing is sent and the code already
    sent stays valid, with the same answer. A client address that asks more than
    ``sign_in_max_requests_address`` times within ``sign_in_request_window_minutes`` gets a
    generic 429, whatever the address asked for (only when the client address is known).
    """
    client = _client(request, settings)
    if client is not None:
        wait = Throttle(settings).count_request(db, client)
        db.commit()
        if wait:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                msg("error.too_many_requests"),
                headers={"Retry-After": str(wait)},
            )
    sent = SignInSentOut(
        detail=msg("auth.sign_in_sent", minutes=SIGN_IN_MINUTES),
        minutes=SIGN_IN_MINUTES,
        resend_seconds=int(settings.sign_in_resend_seconds),
    )
    try:
        address = normalise_email(body.email)
    except ValueError:
        return sent
    user = db.scalar(select(User).where(User.email == address, User.active))
    if user is not None and may_send_sign_in(
        db, user, settings.sign_in_resend_seconds, settings.sign_in_max_per_hour
    ):
        send_sign_in(db, user, settings, mailer, background, welcome=False, language=body.language)
    db.commit()
    return sent


def _client(request: Request, settings: Settings) -> str | None:
    return client_address(
        request.client.host if request.client else None,
        request.headers.get("x-real-ip"),
        request.headers.get("x-forwarded-for"),
        settings.trusted_networks(),
    )


def _set_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(settings.session_hours * 3600),
        httponly=True,
        samesite="strict",
        # Always Secure in production (the settings refuse production without it).
        secure=settings.session_cookie_secure or settings.app_env == "production",
        path="/",
    )


def _finish(
    db: Session,
    response: Response,
    settings: Settings,
    outcome: tuple[Principal, str],
    throttle: Throttle,
    keys: list[tuple[str, str]],
) -> UserOut:
    throttle.success(db, keys)
    db.commit()
    principal, token = outcome
    _set_cookie(response, token, settings)
    user = db.get(User, principal.id)
    assert user is not None
    return user_out(user)


@router.post(
    "/auth/code",
    response_model=UserOut,
    responses=_responses("Wrong or expired code"),
)
def sign_in_with_code(
    body: SignInCodeIn, request: Request, response: Response, db: Db, idp: Idp, settings: Config
) -> UserOut:
    """Sign in with the email address and the 6-digit code; set the session cookie.

    Throttled per address and per client address (ADR 0015): while
    delayed or locked the answer is a generic 429 with ``Retry-After`` and the code is not
    checked. Wrong codes, unknown and blocked addresses all answer the same 401.
    """
    throttle = Throttle(settings)
    keys = throttle_keys(body.email, _client(request, settings))
    wait = throttle.retry_after(db, keys)
    if wait:
        db.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY, headers={"Retry-After": str(wait)}
        )
    outcome = idp.sign_in_with_code(db, body.email, body.code)
    if outcome is None:
        db.rollback()
        throttle.failure(db, keys)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, msg("error.wrong_code"))
    return _finish(db, response, settings, outcome, throttle, keys)


@router.post(
    "/auth/link",
    response_model=UserOut,
    responses=_responses("Expired or used link"),
)
def sign_in_with_link(
    body: SignInLinkIn, request: Request, response: Response, db: Db, idp: Idp, settings: Config
) -> UserOut:
    """Sign in with the token of the email's link; set the session cookie.

    The link opens a page with a **Sign in** button that calls this endpoint, so a mail scanner
    that opens links cannot use it up (ADR 0023). Failures are counted per client address.
    """
    throttle = Throttle(settings)
    address = _client(request, settings)
    keys = throttle_keys(None, address)
    wait = throttle.retry_after(db, keys)
    if wait:
        db.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY, headers={"Retry-After": str(wait)}
        )
    outcome = idp.sign_in_with_link(db, body.token)
    if outcome is None:
        db.rollback()
        throttle.failure(db, keys)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, msg("error.link_invalid"))
    return _finish(db, response, settings, outcome, throttle, keys)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Db, idp: Idp) -> None:
    """End the session and clear the cookie."""
    token = request.cookies.get(COOKIE_NAME)
    if token:
        idp.logout(db, token)
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/auth/me", response_model=UserOut)
def me(user: CurrentUser, db: Db) -> UserOut:
    """Return the logged-in user's profile (401 if not logged in)."""
    row = db.get(User, user.id)
    assert row is not None
    return user_out(row)


@router.patch("/auth/me", response_model=UserOut)
def change_profile(body: ProfilePatch, user: CurrentUser, db: Db) -> UserOut:
    """Change one's own name or interface language (ADR 0023).

    The role and the email address are changed by an administrator.
    """
    row = db.get(User, user.id)
    assert row is not None
    if body.name is not None:
        if not body.name.strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, msg("error.bad_name"))
        row.name = body.name.strip()
    if body.language is not None:
        row.language = body.language
    db.commit()
    return user_out(row)
