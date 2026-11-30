"""Format of an installation token (ADR 0014 Part A, A2).

A hub administrator issues one token per municipal installation. It carries the
installation's id, so an installation that has never reached the hub can still sign an offline
submission file with nothing but its token (A3)::

    sn_inst_<installation id>_<secret>
    sn_inst_6f1c2a4e-1b7d-4c55-9a43-2a0f6d7c9e10_Q2x…

The id is not secret; the secret part is. The hub stores only ``SHA-256(token)`` and the
derived offline key, never the token.
"""

from __future__ import annotations

import secrets
import uuid

__all__ = ["TOKEN_PREFIX", "installation_id_of", "new_token"]

TOKEN_PREFIX = "sn_inst_"
_ID_LENGTH = 36  # canonical UUID text, with hyphens


def new_token(installation_id: uuid.UUID) -> str:
    """Return a new random token for an installation."""
    return f"{TOKEN_PREFIX}{installation_id}_{secrets.token_urlsafe(32)}"


def installation_id_of(token: str) -> uuid.UUID | None:
    """Return the installation id a token carries, or ``None`` if it is not such a token."""
    if not token.startswith(TOKEN_PREFIX):
        return None
    rest = token[len(TOKEN_PREFIX) :]
    if len(rest) < _ID_LENGTH + 2 or rest[_ID_LENGTH] != "_":
        return None
    try:
        parsed = uuid.UUID(rest[:_ID_LENGTH])
    except ValueError:
        return None
    return parsed if str(parsed) == rest[:_ID_LENGTH] else None
