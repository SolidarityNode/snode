"""Submissions of parameter overrides from municipal installations (ADR 0014 A10; #122).

An installation proposes the rows of its parameter set it changed (ADR 0021). They arrive like
facility corrections (token or offline file, idempotent by the installation's UUID, withdrawn
until review starts). The hub:

1. checks the scope: the installation's **own study area**;
2. checks the rows inside the study area's latest parameter set, with the rules of an upload; a
   submission that breaks one is rejected at once (``rejected_by_validation``);
3. shows each row next to the value of the municipality's package, both with their intervals, and
   marks a **conflict** when the hub changed the row since that package (A8);
4. on approval saves the next version of the parameter set with the rows in it, each with its
   source (:func:`solidaritynode_backend.services.hub.parameters.adopt`). The next package
   carries it; nothing changes in the installation's own overrides.
"""

from __future__ import annotations

import csv
import uuid
from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import ValidationError
from sqlalchemy import RowMapping, text
from sqlalchemy.orm import Session

from solidaritynode_backend.config import Settings
from solidaritynode_backend.messages import msg
from solidaritynode_backend.schemas.hub import ParameterSubmissionIn
from solidaritynode_backend.services.hub.common import HubError, jsonb, submission_state
from solidaritynode_backend.services.hub.parameters import (
    adopt,
    check_adoption,
    latest_parameter_set,
    rows_by_key,
)
from solidaritynode_backend.services.hub.sources import latest_sources, source_path
from solidaritynode_backend.services.parameter_overrides import (
    Kind,
    key_of,
    normalise,
    row_sha256,
)
from solidaritynode_backend.services.parameter_proposals import (
    names,
    parameter_info,
    show_proposal,
    widening_of,
)

__all__ = [
    "approve",
    "detail",
    "list_submissions",
    "published",
    "receive",
    "reject",
    "start_review",
    "statuses",
    "withdraw",
]

ADOPTED_LICENCE = "CC-BY-4.0"
"""Licence of data a municipality submits, as for its facility corrections."""

type Rows = dict[tuple[str, ...], dict[str, str]]


# --- Receiving ------------------------------------------------------------------------------


def receive(
    db: Session,
    settings: Settings,
    inst: Mapping[str, Any],
    payload: Mapping[str, Any],
    *,
    offline: bool = False,
) -> uuid.UUID:
    """Store a submission for review (or find the one already stored) and return its UUID.

    Raises:
        HubError: 422 for rows that cannot be read, 403 for another study area, 409 for a UUID of
            another installation or a study area that is not registered.
    """
    try:
        body = ParameterSubmissionIn.model_validate(payload)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(x) for x in first["loc"])
        raise HubError("hub.parameter_submission.bad", detail=f"{where}: {first['msg']}") from None
    found = db.execute(
        text("SELECT installation_id FROM hub_parameter_submissions WHERE submission_uuid = :u"),
        {"u": body.id},
    ).scalar_one_or_none()
    if found is not None:
        if found != inst["id"]:
            raise HubError("hub.submission.other_installation", status=409, id=body.id)
        return body.id
    area = str(inst["study_area_id"])
    if body.study_area_id != area:
        raise HubError(
            "hub.parameter_submission.other_area",
            status=403,
            id=body.study_area_id,
            expected=area,
        )
    if not db.execute(text("SELECT 1 FROM hub_study_areas WHERE id = :s"), {"s": area}).first():
        raise HubError("hub.submission.study_area_missing", status=409, id=area)
    rows = [
        {
            "kind": r.kind,
            "row": normalise(r.kind, r.row),
            "based_on": normalise(r.kind, r.based_on) if r.based_on is not None else None,
            "source": r.source,
        }
        for r in body.rows
    ]
    problem = ""
    try:
        check_adoption(db, settings, area, rows)
    except HubError as exc:
        problem = str(exc)
    db.execute(
        text(
            "INSERT INTO hub_parameter_submissions (submission_uuid, installation_id, "
            "study_area_id, status, base_package_version, rows, comment, submitted_by, "
            "submitter_role, offline, decided_at, decision_comment) VALUES (:u, :i, :s, "
            "CAST(:st AS text), :v, CAST(:rows AS jsonb), :c, :by, :role, :o, "
            "CASE WHEN CAST(:st AS text) = 'rejected' THEN now() END, :problem)"
        ),
        {
            "u": body.id,
            "i": inst["id"],
            "s": area,
            "st": "rejected" if problem else "pending",
            "v": body.base_package_version,
            "rows": jsonb(rows),
            "c": body.comment,
            "by": body.submitted_by,
            "role": body.submitter_role,
            "o": offline,
            "problem": problem,
        },
    )
    return body.id


def withdraw(db: Session, inst: Mapping[str, Any], submission_id: uuid.UUID) -> bool:
    """Withdraw a submission before its review starts; ``False`` if there is no such one.

    Raises:
        HubError: 409 once review started or it was decided.
    """
    row = (
        db.execute(
            text(
                "SELECT * FROM hub_parameter_submissions WHERE submission_uuid = :u "
                "AND installation_id = :i FOR UPDATE"
            ),
            {"u": submission_id, "i": inst["id"]},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return False
    if row["status"] != "withdrawn":
        if row["status"] != "pending" or row["review_started_at"] is not None:
            raise HubError("hub.submission.review_started", status=409, id=submission_id)
        db.execute(
            text(
                "UPDATE hub_parameter_submissions SET status = 'withdrawn', decided_at = now(), "
                "decision_comment = :c WHERE id = :id"
            ),
            {"c": msg("hub.submission.withdrawn_note"), "id": row["id"]},
        )
    return True


# --- What the installation reads ------------------------------------------------------------


def statuses(
    db: Session, inst: Mapping[str, Any], submission_ids: Iterable[uuid.UUID]
) -> list[dict[str, Any]]:
    """The hub's view of the installation's own parameter submissions."""
    out = []
    for row in db.execute(
        text(
            "SELECT s.*, d.name AS decided_by_name FROM hub_parameter_submissions s "
            "LEFT JOIN users d ON d.id = s.decided_by "
            "WHERE s.installation_id = :i AND s.submission_uuid = ANY(:ids)"
        ),
        {"i": inst["id"], "ids": list(submission_ids)},
    ).mappings():
        out.append(
            {
                "id": str(row["submission_uuid"]),
                "kind": "parameters",
                "changeset_id": int(row["id"]),
                "state": submission_state(row),
                "comment": row["decision_comment"],
                "decided_at": row["decided_at"],
                "decided_by": row["decided_by_name"],
                "review_started": row["review_started_at"] is not None,
                "summary": None,
                "errors": int(submission_state(row) == "rejected_by_validation"),
                "entries": [],
                "conflicts": [
                    {
                        "facility_id": None,
                        "row_no": p["row_no"],
                        "fields": [],
                        "resolution": p["resolution"],
                    }
                    for p in _shown(db, row)
                    if p["conflict"]
                ],
            }
        )
    return out


def published(db: Session, inst: Mapping[str, Any]) -> dict[str, list[int]]:
    """The installation's approved submissions each published package holds, by package version.

    A package holds one when its parameter set is the version that adopted the rows, or a later
    one that still has them.
    """
    approved = [
        (
            int(r["id"]),
            int(r["adopted_version"]),
            {
                key_of(p["kind"], p["row"]): row_sha256(p["kind"], p["row"])
                for n, p in enumerate(r["rows"], start=1)
                if r["resolutions"].get(str(n)) != "hub"
            },
        )
        for r in db.execute(
            text(
                "SELECT * FROM hub_parameter_submissions WHERE installation_id = :i "
                "AND study_area_id = :s AND status = 'approved' ORDER BY id"
            ),
            {"i": inst["id"], "s": inst["study_area_id"]},
        ).mappings()
    ]
    out: dict[str, list[int]] = {}
    if not approved:
        return out
    held: dict[int, dict[tuple[str, ...], str]] = {}
    for pkg in db.execute(
        text(
            "SELECT p.version AS package_version, s.* FROM hub_packages p "
            "JOIN hub_parameter_sets s ON s.id = p.parameter_set_id "
            "WHERE p.study_area_id = :s AND p.status = 'published' AND s.version >= :first"
        ),
        {"s": inst["study_area_id"], "first": min(a[1] for a in approved)},
    ).mappings():
        version = int(pkg["version"])
        if version not in held:
            held[version] = {
                key: row_sha256(key[0], row)  # type: ignore[arg-type]
                for key, row in rows_by_key(pkg).items()
            }
        out[str(pkg["package_version"])] = [
            submission
            for submission, adopted, rows in approved
            if version >= adopted and rows.items() <= held[version].items()
        ]
    return out


# --- Review ---------------------------------------------------------------------------------


def _hub_rows(db: Session, study_area_id: str) -> Rows:
    latest = latest_parameter_set(db, study_area_id)
    return rows_by_key(latest) if latest else {}


def _differs(kind: Kind, a: Mapping[str, str] | None, b: Mapping[str, str] | None) -> bool:
    """Whether two rows of one key draw something else (or only one of them exists)."""
    if a is None or b is None:
        return a is not b
    return row_sha256(kind, a) != row_sha256(kind, b)


def _is_conflict(proposal: Mapping[str, Any], now: Mapping[str, str] | None) -> bool:
    """The hub changed the row since the municipality's package, and not to the proposed value."""
    kind = proposal["kind"]
    return _differs(kind, proposal["based_on"], now) and _differs(kind, proposal["row"], now)


def _shown(
    db: Session, row: Mapping[str, Any] | RowMapping, hub: Rows | None = None
) -> list[dict[str, Any]]:
    """The proposals of a submission as shown.

    While it is pending, conflicts are those with the hub now; an approved one keeps those it was
    decided with, and one that is rejected or withdrawn has nothing left to resolve.
    """
    pending = row["status"] == "pending"
    if hub is None:
        hub = _hub_rows(db, str(row["study_area_id"]))
    values = [r for key, r in hub.items() if key[0] == "values"]
    proposed = {key_of(p["kind"], p["row"]): p["row"] for p in row["rows"]}
    after = [r for key, r in (hub | proposed).items() if key[0] == "values"]
    widening = (widening_of(values), widening_of(after))
    out = []
    for n, p in enumerate(row["rows"], start=1):
        now = hub.get(key_of(p["kind"], p["row"])) if pending else p.get("hub_row")
        out.append(
            show_proposal(
                n,
                p,
                widening,
                now,
                conflict=_is_conflict(p, now) if pending else bool(p.get("conflict")),
                resolution=row["resolutions"].get(str(n)),
            )
        )
    return out


_COLUMNS = (
    "s.*, i.name AS installation_name, d.name AS decided_by_name, "
    "r.name AS review_started_by_name, jsonb_array_length(s.rows) AS row_count"
)
_FROM = (
    "FROM hub_parameter_submissions s JOIN hub_installations i ON i.id = s.installation_id "
    "LEFT JOIN users d ON d.id = s.decided_by LEFT JOIN users r ON r.id = s.review_started_by"
)


def list_submissions(db: Session) -> list[dict[str, Any]]:
    """Every parameter submission received, newest first (without its rows)."""
    return [
        dict(r)
        for r in db.execute(text(f"SELECT {_COLUMNS} {_FROM} ORDER BY s.id DESC")).mappings()
    ]


def _one(db: Session, submission_id: int, *, lock: bool = False) -> dict[str, Any]:
    row = (
        db.execute(
            text(
                f"SELECT {_COLUMNS} {_FROM} WHERE s.id = :id" + (" FOR UPDATE OF s" if lock else "")
            ),
            {"id": submission_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HubError("hub.parameter_submission.not_found", status=404, id=submission_id)
    return dict(row)


def _catalogue(
    settings: Settings, source: Mapping[str, Any] | None, column: str
) -> list[dict[str, str]]:
    if source is None:
        return []
    with source_path(settings, source).open(encoding="utf-8-sig", newline="") as handle:
        return names(list(csv.DictReader(handle)), column)


def detail(db: Session, settings: Settings, submission_id: int) -> dict[str, Any]:
    """One submission with its rows next to the package's, and the words to show them.

    Raises:
        HubError: If it does not exist.
    """
    row = _one(db, submission_id)
    latest = latest_sources(db)
    return {
        **row,
        "proposals": {
            "rows": _shown(db, row),
            "groups": _catalogue(settings, latest.get("groups"), "group_id"),
            "services": _catalogue(settings, latest.get("services"), "service_id"),
            "parameters": parameter_info(),
        },
    }


def start_review(db: Session, submission_id: int, user_id: int) -> None:
    """Record that an administrator started the review: no withdrawal after it (ADR 0014 A4)."""
    db.execute(
        text(
            "UPDATE hub_parameter_submissions SET review_started_at = now(), "
            "review_started_by = :u WHERE id = :id AND status = 'pending' "
            "AND review_started_at IS NULL"
        ),
        {"u": user_id, "id": submission_id},
    )


def _to_decide(db: Session, submission_id: int) -> dict[str, Any]:
    """Lock a submission that may be decided now: pending, with its review started."""
    row = _one(db, submission_id, lock=True)
    if row["status"] != "pending":
        raise HubError(
            "hub.parameter_submission.decided", status=409, id=submission_id, state=row["status"]
        )
    if row["review_started_at"] is None:
        raise HubError("hub.submission.review_not_started", status=409, id=submission_id)
    return row


def approve(
    db: Session,
    settings: Settings,
    submission_id: int,
    user_id: int,
    comment: str = "",
    resolutions: Mapping[int, str] | None = None,
) -> int:
    """Adopt the proposed rows into the study area's parameter set (administrators).

    Args:
        db: Hub database session (the caller commits).
        settings: Hub settings.
        submission_id: The submission.
        user_id: Hub administrator.
        comment: Decision comment, returned to the municipality.
        resolutions: For each conflicting row, by its number: ``municipality`` (adopt the
            proposed value) or ``hub`` (keep the hub's; the row is not adopted).

    Returns:
        The version of the parameter set that holds the adopted rows.

    Raises:
        HubError: If it is not pending or its review has not started, a conflict is not resolved,
            no row would be adopted, or the set with the rows breaks a rule.
    """
    row = _to_decide(db, submission_id)
    hub = _hub_rows(db, str(row["study_area_id"]))
    chosen: dict[str, str] = {}
    decided = []
    adopted = []
    for n, p in enumerate(row["rows"], start=1):
        now = hub.get(key_of(p["kind"], p["row"]))
        conflict = _is_conflict(p, now)
        if conflict:
            choice = (resolutions or {}).get(n)
            if choice is None:
                raise HubError(
                    "hub.parameter_submission.unresolved_conflicts", status=409, id=submission_id
                )
            chosen[str(n)] = choice
        if chosen.get(str(n)) != "hub":
            adopted.append(p)
        decided.append({**p, "conflict": conflict, "hub_row": now if conflict else None})
    if not adopted:
        raise HubError("hub.parameter_submission.nothing_adopted", status=409, id=submission_id)
    installation = str(row["installation_name"])
    version = adopt(
        db,
        settings,
        str(row["study_area_id"]),
        adopted,
        {
            "version": row["created_at"].date().isoformat(),
            "licence": ADOPTED_LICENCE,
            "attribution": msg("hub.parameter_submission.attribution", installation=installation),
        },
        msg("hub.parameter_submission.adopted", installation=installation, id=submission_id),
        user_id,
    )
    db.execute(
        text(
            "UPDATE hub_parameter_submissions SET status = 'approved', decided_by = :u, "
            "decided_at = now(), decision_comment = :c, adopted_version = :v, "
            "rows = CAST(:rows AS jsonb), resolutions = CAST(:res AS jsonb) WHERE id = :id"
        ),
        {
            "u": user_id,
            "c": comment,
            "v": version,
            "rows": jsonb(decided),
            "res": jsonb(chosen),
            "id": submission_id,
        },
    )
    return version


def reject(db: Session, submission_id: int, user_id: int, comment: str) -> None:
    """Reject a submission: nothing is adopted, and it stays in the history.

    Raises:
        HubError: If it is not pending or its review has not started.
    """
    _to_decide(db, submission_id)
    db.execute(
        text(
            "UPDATE hub_parameter_submissions SET status = 'rejected', decided_by = :u, "
            "decided_at = now(), decision_comment = :c WHERE id = :id"
        ),
        {"u": user_id, "c": comment, "id": submission_id},
    )
