"""Submissions from a municipal installation to the hub (ADR 0014 Part A).

An analyst or administrator proposes facility changes to the hub. A submission never changes
the installation's active data: the hub validates it, a hub administrator approves or rejects
it and publishes a new package version, and an administrator here imports that version with
the usual preview and confirm.

* **Local validation first**, with the hub's own validator
  (:mod:`solidaritynode_backend.services.hub.facilities`) on the facilities of the active data
  version (:class:`~solidaritynode_backend.services.hub.facilities.DataVersionFeatureSource`):
  personal-data columns and values are dropped here. Only the sanitised template rows, the
  changeset and the comment leave the installation; never the original file.
* **Parameter overrides** (A10; :func:`propose_overrides`): each saved override set becomes a
  submission of kind ``parameters`` with its changed rows. Rows computed from the installation's
  own operation data are never part of one (Part B and ADR 0010 are not decided), and
  :func:`payload`, which every way out of the installation uses, refuses them again.
* **Who submitted** travels as a stable pseudonymous id per user (``u-…``) and the role; only
  this installation can resolve it (:func:`pseudonyms`, administrators only).
* **Lifecycle** (``submissions.status``): ``draft → sent → received → rejected_by_validation |
  pending_review → approved | rejected → published → imported``, and ``withdrawn``; every
  transition is stored in ``submission_events``.
* **Every network call runs in the worker** (``hub_sync`` and ``hub_download``, ADR 0006), never
  in a request handler; the screens read the stored status. The installation opens every
  connection (ADR 0012).
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import logging
import secrets
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from collections.abc import Callable, Collection, Iterator, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Engine, RowMapping, select, text
from sqlalchemy.orm import Session

from solidaritynode_backend.config import Settings
from solidaritynode_backend.installation_token import installation_id_of
from solidaritynode_backend.jobs import JobContext, PostgresJobRunner
from solidaritynode_backend.messages import msg
from solidaritynode_backend.orm import DataVersion, ParameterOverrideRow, ParameterOverrideSet
from solidaritynode_backend.services.hub.common import HubError, check, jsonb
from solidaritynode_backend.services.hub.facilities import (
    DataVersionFeatureSource,
    ImportRequest,
    Parsed,
    build_changeset,
    manual_rows,
    parse_file,
)
from solidaritynode_backend.services.hub.installations import offline_key
from solidaritynode_backend.services.packages import stage_upload
from solidaritynode_backend.services.parameter_overrides import (
    OverrideRow,
    as_text,
    effective_set,
    key_of,
    known_ids,
    latest_set,
    override_rows,
    package_rows,
    resolves,
    row_sha256,
    validate_overrides,
)
from solidaritynode_backend.services.parameter_proposals import (
    names,
    parameter_info,
    show_proposal,
    widening_of,
)

__all__ = [
    "DOWNLOAD_JOB_KIND",
    "SYNC_JOB_KIND",
    "HubUnreachableError",
    "create_draft",
    "export_offline",
    "hub_link",
    "manual_draft",
    "mark_imported",
    "payload",
    "propose_overrides",
    "pseudonyms",
    "queue_sync",
    "request_download",
    "run_download",
    "run_sync",
    "send",
    "submissions_of_sets",
    "withdraw",
]

log = logging.getLogger("solidaritynode.submissions")

SYNC_JOB_KIND = "hub_sync"
DOWNLOAD_JOB_KIND = "hub_download"
SYNC_LOCK = 772_014  # advisory lock: at most one sync at a time (ADR 0014 A5)
BACKOFF_FIRST_S = 60
BACKOFF_MAX_S = 3600
TIMEOUT_S = 30
STATUSES = (
    "draft",
    "sent",
    "received",
    "rejected_by_validation",
    "pending_review",
    "approved",
    "rejected",
    "published",
    "imported",
    "withdrawn",
)
POLLED = ("sent", "received", "pending_review", "approved")
POLL_PAGE = 500
"""Most submission ids the hub answers for in one status request (its query limit)."""


type Row = Mapping[str, Any] | RowMapping


class HubUnreachableError(RuntimeError):
    """The hub did not answer (network, DNS, timeout, TLS)."""


# --- Talking to the hub (worker only) ---------------------------------------------------------

type Transport = Callable[[str, str, Mapping[str, str], bytes | None], tuple[int, bytes]]


def urllib_transport(
    method: str, url: str, headers: Mapping[str, str], body: bytes | None
) -> tuple[int, bytes]:
    """Send one HTTP request with the standard library (TLS certificates verified)."""
    request = urllib.request.Request(url, data=body, method=method, headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return int(response.status), response.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read()
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise HubUnreachableError(str(getattr(exc, "reason", exc))) from None


TRANSPORT: Transport = urllib_transport
"""The transport used by the worker; tests replace it with one that calls a hub app."""


class HubClient:
    """The hub's installation API, authenticated by the installation token."""

    def __init__(self, settings: Settings, transport: Transport | None = None) -> None:
        """Use the configured hub address and token."""
        self.base = settings.hub_url.rstrip("/")
        self.token = settings.hub_token.get_secret_value()
        self.transport = transport or TRANSPORT

    def call(
        self,
        method: str,
        path: str,
        body: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> tuple[int, Any]:
        """Return ``(status, JSON or bytes)``; raise :class:`HubUnreachableError`."""
        query = "?" + urllib.parse.urlencode(params, doseq=True) if params else ""
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body, default=str).encode()
            headers["Content-Type"] = "application/json"
        status, content = self.transport(method, f"{self.base}{path}{query}", headers, data)
        try:
            return status, json.loads(content) if content[:1] in (b"{", b"[") else content
        except ValueError:
            return status, content


# --- Pseudonyms ---------------------------------------------------------------------------------


def pseudonym(db: Session, user_id: int) -> str:
    """Return the stable pseudonymous id of a user (created on first use)."""
    found = db.execute(
        text("SELECT pseudonym FROM user_pseudonyms WHERE user_id = :u"), {"u": user_id}
    ).scalar_one_or_none()
    if found is not None:
        return str(found)
    value = "u-" + secrets.token_hex(4)
    db.execute(
        text("INSERT INTO user_pseudonyms (user_id, pseudonym) VALUES (:u, :p)"),
        {"u": user_id, "p": value},
    )
    return value


def pseudonyms(db: Session) -> list[dict[str, Any]]:
    """Return the mapping pseudonym → user name (administrators of this installation only)."""
    return [
        dict(r)
        for r in db.execute(
            text(
                "SELECT p.pseudonym, u.name, u.role FROM user_pseudonyms p "
                "JOIN users u ON u.id = p.user_id ORDER BY u.name"
            )
        ).mappings()
    ]


# --- Drafts -------------------------------------------------------------------------------------


def _active(db: Session) -> DataVersion:
    dv = db.scalar(select(DataVersion).where(DataVersion.active))
    if dv is None:
        raise HubError("error.no_data", status=409)
    return dv


def _event(
    db: Session,
    submission_id: uuid.UUID,
    old: str | None,
    new: str,
    *,
    user_id: int | None = None,
    hub: str | None = None,
    note: str = "",
) -> None:
    db.execute(
        text(
            "INSERT INTO submission_events (submission_id, from_status, to_status, by_user, "
            "by_hub, note) VALUES (:s, :f, :t, :u, :h, :n)"
        ),
        {"s": submission_id, "f": old, "t": new, "u": user_id, "h": hub, "n": note},
    )


def _store_draft(
    db: Session,
    settings: Settings,
    user_id: int,
    municipality: str,
    kind: str,
    file_name: str,
    parsed: Parsed,
    comment: str,
    complete_list: bool,
    is_correction: bool,
) -> uuid.UUID:
    dv = _active(db)
    source = DataVersionFeatureSource(db, dv.id)
    request = ImportRequest(
        municipality,
        source="municipal submission",
        complete_list=complete_list,
        is_correction=is_correction,
    )
    items, report = build_changeset(db, settings, request, parsed, source)
    summary = {a: sum(1 for i in items if i["action"] == a) for a in ("add", "update", "close")}
    if complete_list:
        report.append(
            check(
                "hub.import.complete_list",
                "warning",
                count=summary["close"],
                municipality=municipality,
            )
        )
    stored_report = {
        "file": file_name,
        "rows": len(parsed.rows),
        "entries": report,
        "errors": sum(1 for c in report if c["severity"] == "error"),
        "warnings": sum(1 for c in report if c["severity"] == "warning"),
        "summary": summary,
    }
    # The rows as validated: template columns only, personal values already cleared.
    rows = [{"row": n, "values": values} for n, values in parsed.rows]
    submission_id = uuid.uuid4()
    db.execute(
        text(
            "INSERT INTO submissions (id, municipality_id, kind, data_version_id, package_id, "
            "base_package_version, file_name, comment, complete_list, is_correction, rows, "
            "report, items, created_by) VALUES (:id, :m, :k, :dv, :pkg, :v, :f, :c, :cl, :corr, "
            "CAST(:rows AS jsonb), CAST(:r AS jsonb), CAST(:i AS jsonb), :u)"
        ),
        {
            "id": submission_id,
            "m": municipality,
            "k": kind,
            "dv": dv.id,
            "pkg": dv.package_id,
            "v": dv.version,
            "f": file_name,
            "c": comment,
            "cl": complete_list,
            "corr": is_correction,
            "rows": jsonb(rows),
            "r": jsonb(stored_report),
            "i": jsonb(items),
            "u": user_id,
        },
    )
    pseudonym(db, user_id)
    _event(db, submission_id, None, "draft", user_id=user_id)
    return submission_id


def create_draft(
    db: Session,
    settings: Settings,
    user_id: int,
    municipality: str,
    file_name: str,
    data: bytes,
    comment: str = "",
    complete_list: bool = False,
    is_correction: bool = False,
) -> uuid.UUID:
    """Validate an uploaded template file locally and store it as a draft.

    Raises:
        HubError: On a file that cannot be read, a municipality that is not core, no data.
    """
    if len(data) > settings.hub_max_facility_file_mb * 1024 * 1024:
        raise HubError("hub.source.too_large", status=413, limit=settings.hub_max_facility_file_mb)
    parsed = parse_file(settings, file_name, data)
    return _store_draft(
        db,
        settings,
        user_id,
        municipality,
        "import",
        file_name,
        parsed,
        comment,
        complete_list,
        is_correction,
    )


def manual_draft(
    db: Session,
    settings: Settings,
    user_id: int,
    municipality: str,
    facility_id: str | None,
    values: Mapping[str, Any],
    services: list[Mapping[str, Any]],
    close: bool,
    comment: str,
) -> uuid.UUID:
    """Turn the edit form into template rows and store a validated draft.

    Raises:
        HubError: If the facility is not in the active data version.
    """
    dv = _active(db)
    current = None
    if facility_id:
        current = DataVersionFeatureSource(db, dv.id).existing(municipality).get(facility_id)
        if current is None:
            raise HubError("hub.error.facility_not_found", status=404, id=facility_id)
    rows = manual_rows(current, municipality, facility_id, values, services, close)
    return _store_draft(
        db,
        settings,
        user_id,
        municipality,
        "manual",
        "edit form",
        Parsed(rows),
        comment,
        False,
        False,
    )


# --- Parameter overrides (ADR 0014 A10) --------------------------------------------------------


def _operation_keys(db: Session, package_id: str) -> set[tuple[str, ...]]:
    """Keys the newest override set marks as computed from operation data: they stay here."""
    return {
        key_of(o.kind, o.row)
        for o in override_rows(db, package_id, latest_set(db, package_id))
        if o.from_operation_data
    }


def _proposal_key(proposal: Mapping[str, Any]) -> tuple[str, ...]:
    return key_of(proposal["kind"], proposal["row"])


_NOT_TAKEN_BACK = (
    "NOT EXISTS (SELECT 1 FROM submission_events e WHERE e.submission_id = s.id AND e.note = :n)"
)
"""Condition on ``submissions s``: no value of it was marked as operation data since (``:n`` is
the message ``submission.now_local_only``)."""


def _keep_local(
    db: Session,
    settings: Settings,
    package_id: str,
    local: set[tuple[str, ...]],
    user_id: int,
) -> None:
    """Take back open submissions with a value now marked as computed from operation data.

    A draft, or an exported file the hub has not acknowledged (ADR 0014 A3), is withdrawn here at
    once. Any other may be in the hub even without its reply (it can be lost), so the next sync
    asks the hub, also for one its submitter withdrew here before the hub had answered.
    """
    if not local:
        return
    asked = False
    note = msg("submission.now_local_only")
    for sub in db.execute(
        text(
            "SELECT * FROM submissions s WHERE kind = 'parameters' AND package_id = :p AND NOT "
            "withdraw_requested AND (status IN ('draft', 'sent', 'received', 'pending_review') "
            "OR status = 'withdrawn' AND sent_at IS NOT NULL AND NOT offline "
            f"AND hub_changeset_id IS NULL AND {_NOT_TAKEN_BACK}) "
            "ORDER BY override_set FOR UPDATE"
        ),
        {"p": package_id, "n": note},
    ).mappings():
        if not any(_proposal_key(p) in local for p in sub["rows"]):
            continue
        if sub["status"] == "draft" or (sub["offline"] and sub["hub_changeset_id"] is None):
            _set_status(db, sub, "withdrawn", user_id=user_id, note=note)
            continue
        _request_withdrawal(db, sub, note, user_id)
        asked = True
    if asked and settings.hub_link_enabled:
        queue_sync(db)


def _request_withdrawal(db: Session, sub: Row, note: str, user_id: int | None = None) -> None:
    """Have the next sync ask the hub to withdraw a submission."""
    db.execute(
        text("UPDATE submissions SET withdraw_requested = true WHERE id = :i"), {"i": sub["id"]}
    )
    _event(db, sub["id"], sub["status"], sub["status"], user_id=user_id, note=note)


def _told(
    db: Session,
    package_id: str,
    overrides: Mapping[tuple[str, ...], OverrideRow],
    private: Collection[str],
) -> dict[tuple[str, ...], Mapping[str, Any]]:
    """The last proposal submitted per key, so that a save proposes only what changed since.

    A submission taken back because of a value from operation data does not count: its other rows
    are proposed again. So are those of a submission the hub refused, once one of its rows was
    corrected or removed; until then the hub would refuse them again, with whatever is next to
    them. One the hub refused without checking its rows (no ``hub_changeset_id``) never counts.

    Args:
        db: Session of a municipal installation.
        package_id: The package id the submissions override.
        overrides: The override rows now, by key, without those from operation data.
        private: The sources that stay here (:func:`_private_sources`).
    """
    told: dict[tuple[str, ...], Mapping[str, Any]] = {}
    for sub in db.execute(
        text(
            "SELECT s.rows, s.status, s.hub_changeset_id FROM submissions s "
            "WHERE s.kind = 'parameters' AND s.package_id = :p "
            f"AND {_NOT_TAKEN_BACK} ORDER BY s.override_set"
        ),
        {"p": package_id, "n": msg("submission.now_local_only")},
    ).mappings():
        rows = {_proposal_key(p): p for p in sub["rows"]}
        if sub["status"] == "rejected_by_validation" and (
            sub["hub_changeset_id"] is None
            or not all(
                key in overrides and _is_told(p, overrides[key], private) for key, p in rows.items()
            )
        ):
            continue
        told.update(rows)
    return told


def _with_what_they_need(
    db: Session, dv: DataVersion, new: list[OverrideRow], told: list[OverrideRow]
) -> tuple[list[OverrideRow], list[OverrideRow]]:
    """Make the changed rows a proposal the hub can check, and approve, by itself.

    Some rows stand only together: a service whose staff travel and its staff time limits, a
    service and the productivity of its capacity (ADR 0021; always within one service). The hub
    checks a submission next to its own set, which has nothing of an earlier submission that is
    pending or rejected, so a row takes along the submitted rows it needs.

    Args:
        db: Session of a municipal installation.
        dv: The active data version.
        new: Override rows the hub was not told about.
        told: The other override rows, submitted earlier and still not in the package.

    Returns:
        The rows to propose, and those of ``new`` left out: they need a value computed from
        operation data, which stays here, so the hub could only refuse them.
    """

    def stand(rows: list[OverrideRow]) -> bool:
        return not validate_overrides(db, dv, rows)

    if stand(new):
        return new, []
    rows: list[OverrideRow] = []
    left_out: list[OverrideRow] = []
    for service in dict.fromkeys(o.row["service_id"] for o in new):
        mine = [o for o in new if o.row["service_id"] == service]
        needed = [o for o in told if o.row["service_id"] == service]
        if stand(mine):
            needed = []
        elif stand(mine + needed):
            for o in list(needed):
                fewer = [other for other in needed if other is not o]
                if stand(mine + fewer):
                    needed = fewer
        else:
            needed = []
            left_out += [o for o in mine if not stand([o])]
            mine = [o for o in mine if o not in left_out]
        rows += mine + needed
    return rows, left_out


def _private_sources(db: Session, package_id: str) -> set[str]:
    """Source texts that stay here because they also described a value from operation data.

    The form gives one source to a service and to the time limits saved with it. Once one of these
    values is marked, in any override set, the texts it had up to then may tell something about
    the operation data, so they do not leave with the service either.
    """
    texts: dict[tuple[str, ...], set[str]] = {}
    private: set[str] = set()
    for row in db.scalars(
        select(ParameterOverrideRow)
        .join(ParameterOverrideSet, ParameterOverrideSet.id == ParameterOverrideRow.set_id)
        .where(ParameterOverrideSet.package_id == package_id)
        .order_by(ParameterOverrideSet.version)
    ):
        content = {k: as_text(v) for k, v in row.properties.items()}
        source = row.source if row.kind == "services" else content.get("source", "")
        known = texts.setdefault(key_of(row.kind, content), set())  # type: ignore[arg-type]
        known.add(source.strip())
        if row.from_operation_data:
            private |= known
    return private - {""}


def _is_told(told: Mapping[str, Any] | None, o: OverrideRow, private: Collection[str]) -> bool:
    """Whether the hub was sent this row; a source that stays here is not a difference."""
    if told is None or told["row"] != o.row:
        return False
    return o.source in private or told.get("source", "") == o.source


def propose_overrides(
    db: Session, settings: Settings, dv: DataVersion, version: int, user_id: int
) -> dict[str, Any] | None:
    """Turn override set ``version``, just saved, into a submission to the hub (caller commits).

    It holds the rows the hub was not told about yet: new ones and those that changed, with the
    earlier ones they need to stand (:func:`_with_what_they_need`). Left out are rows computed
    from the installation's own operation data (always) and rows that cannot stand without one
    of those, rows whose key does not resolve in the active data, and rows equal to the
    package's. With a hub connection it is queued at once; without one it is a draft, to send
    later or to export as a file.

    A service configuration goes with its source, except one that also described a value from
    operation data (:func:`_private_sources`). The set's note never leaves: it is free text about
    the whole save.

    Args:
        db: Session of a municipal installation.
        settings: Settings (the hub connection).
        dv: The active data version, which the set overrides.
        version: The override set ``N`` just saved, the newest one.
        user_id: Who saved it.

    Returns:
        ``id``, ``status`` and ``published_in`` of the submission; ``None`` when nothing goes to
        the hub.

    Spec: ADR 0014 A10; ADR 0021 "Local overrides in an installation".
    """
    overrides = override_rows(db, dv.package_id, version)
    local = {key_of(o.kind, o.row) for o in overrides if o.from_operation_data}
    _keep_local(db, settings, dv.package_id, local, user_id)
    rest = {key: o for o in overrides if (key := key_of(o.kind, o.row)) not in local}
    private = _private_sources(db, dv.package_id)
    told = _told(db, dv.package_id, rest, private)
    known = known_ids(db, dv)
    values, services = package_rows(db, dv)
    package = {key_of("values", r): r for r in values} | {
        key_of("services", r): r for r in services
    }
    changed = {
        key: o
        for key, o in rest.items()
        if resolves(o, known)
        and not (key in package and row_sha256(o.kind, package[key]) == row_sha256(o.kind, o.row))
    }
    proposed, left_out = _with_what_they_need(
        db,
        dv,
        [o for key, o in changed.items() if not _is_told(told.get(key), o, private)],
        [o for key, o in changed.items() if _is_told(told.get(key), o, private)],
    )
    if not proposed:
        return None
    rows = [
        {
            "kind": o.kind,
            "row": o.row,
            "based_on": package.get(key),
            "source": "" if o.source in private else o.source,
        }
        for key, o in changed.items()
        if o in proposed
    ]
    submission_id = uuid.uuid4()
    db.execute(
        text(
            "INSERT INTO submissions (id, kind, override_set, data_version_id, package_id, "
            "base_package_version, rows, report, items, created_by) VALUES (:id, "
            "'parameters', :n, :dv, :pkg, :v, CAST(:rows AS jsonb), "
            "'{\"entries\": [], \"errors\": 0}', '[]', :u)"
        ),
        {
            "id": submission_id,
            "n": version,
            "dv": dv.id,
            "pkg": dv.package_id,
            "v": dv.version,
            "rows": jsonb(rows),
            "u": user_id,
        },
    )
    pseudonym(db, user_id)
    left = ", ".join(sorted({o.row["service_id"] for o in left_out}))
    why = msg("submission.needs_local_value", services=left) if left else ""
    _event(db, submission_id, None, "draft", user_id=user_id, note=why)
    if settings.hub_link_enabled:
        send(db, settings, user_id, submission_id, None)
    return submissions_of_sets(db, dv.package_id)[version]


def submissions_of_sets(db: Session, package_id: str) -> dict[int, dict[str, Any]]:
    """The submission each override set of a package id became, by set version."""
    return {
        int(row["override_set"]): {k: row[k] for k in ("id", "status", "published_in")}
        for row in db.execute(
            text(
                "SELECT id, status, published_in, override_set FROM submissions "
                "WHERE kind = 'parameters' AND package_id = :p"
            ),
            {"p": package_id},
        ).mappings()
    }


def proposals(db: Session, sub: Row) -> dict[str, Any] | None:
    """The rows of a submission of kind ``parameters`` as the screen shows them, else ``None``."""
    if sub["kind"] != "parameters":
        return None
    dv = db.get_one(DataVersion, sub["data_version_id"])
    widening = (
        widening_of(package_rows(db, dv)[0]),
        widening_of(effective_set(db, dv, sub["override_set"]).values),
    )
    tables: dict[str, list[dict[str, Any]]] = {"groups": [], "services": []}
    for table, props in db.execute(
        text(
            "SELECT table_name, properties FROM data_records WHERE data_version_id = :dv "
            "AND table_name IN ('groups', 'services') ORDER BY row_no"
        ),
        {"dv": dv.id},
    ):
        tables[table].append(props)
    return {
        "rows": [show_proposal(n, p, widening) for n, p in enumerate(sub["rows"], start=1)],
        "groups": names(tables["groups"], "group_id"),
        "services": names(tables["services"], "service_id"),
        "parameters": parameter_info(),
    }


# --- Reading ------------------------------------------------------------------------------------

_COLUMNS = "s.*, u.name AS created_by_name, p.pseudonym AS submitted_by"


def get(db: Session, submission_id: uuid.UUID, *, lock: bool = False) -> dict[str, Any]:
    """Return one submission with its history.

    Raises:
        HubError: If it does not exist.
    """
    row = (
        db.execute(
            text(
                f"SELECT {_COLUMNS} FROM submissions s LEFT JOIN users u ON u.id = s.created_by "
                "LEFT JOIN user_pseudonyms p ON p.user_id = s.created_by WHERE s.id = :i"
                + (" FOR UPDATE OF s" if lock else "")
            ),
            {"i": submission_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HubError("submission.not_found", status=404, id=submission_id)
    out = dict(row)
    out["summary"] = out["report"].get("summary")
    out["errors"] = out["report"].get("errors")
    out["proposals"] = proposals(db, row)
    out["parameter_rows"] = len(row["rows"]) if row["kind"] == "parameters" else None
    out["events"] = [
        dict(e)
        for e in db.execute(
            text(
                "SELECT e.from_status, e.to_status, u.name AS by_user, e.by_hub, e.at, e.note "
                "FROM submission_events e LEFT JOIN users u ON u.id = e.by_user "
                "WHERE e.submission_id = :i ORDER BY e.id"
            ),
            {"i": submission_id},
        ).mappings()
    ]
    # Once the hub refused a withdrawal it has started reviewing: no withdrawal any more.
    refused = msg("submission.withdraw_refused")
    out["withdraw_refused"] = any(e["note"] == refused for e in out["events"])
    return out


def list_submissions(db: Session) -> list[dict[str, Any]]:
    """Return every submission, newest first (without rows and items)."""
    return [
        dict(r)
        for r in db.execute(
            text(
                "SELECT s.id, s.municipality_id, s.kind, s.status, s.file_name, s.comment, "
                "s.complete_list, s.created_at, s.sent_at, s.offline, s.last_error, "
                "s.next_attempt_at, s.hub_comment, s.published_in, s.imported_in, "
                "s.withdraw_requested, s.report->'summary' AS summary, "
                "(s.report->>'errors')::int AS errors, s.override_set, "
                "CASE WHEN s.kind = 'parameters' THEN jsonb_array_length(s.rows) END "
                "AS parameter_rows, s.created_by, u.name AS created_by_name "
                "FROM submissions s LEFT JOIN users u ON u.id = s.created_by "
                "ORDER BY s.created_at DESC"
            )
        ).mappings()
    ]


# --- Sending, withdrawing, offline files --------------------------------------------------------


def queue_sync(db: Session, *, retry_now: bool = False) -> bool:
    """Queue one ``hub_sync`` job unless one is queued or running; return whether queued.

    ``retry_now`` ("Check now" on the Submissions screen) also ends the backoff wait of
    submissions not yet received, so they are tried in this sync.
    """
    if retry_now:
        db.execute(
            text(
                "UPDATE submissions SET next_attempt_at = now() WHERE id IN (SELECT id "
                "FROM submissions WHERE status = 'sent' AND NOT offline "
                "AND hub_changeset_id IS NULL FOR UPDATE SKIP LOCKED)"
            )
        )
    busy = db.execute(
        text("SELECT 1 FROM jobs WHERE kind = :k AND status IN ('queued', 'running') LIMIT 1"),
        {"k": SYNC_JOB_KIND},
    ).first()
    if busy:
        return False
    PostgresJobRunner(db).submit(SYNC_JOB_KIND, {})
    return True


def _set_status(
    db: Session,
    sub: Row,
    new: str,
    *,
    user_id: int | None = None,
    hub: str | None = None,
    note: str = "",
    **fields: object,
) -> None:
    assignments = ", ".join(f"{k} = :{k}" for k in fields)
    db.execute(
        text(
            f"UPDATE submissions SET status = :st, updated_at = now()"
            f"{', ' + assignments if assignments else ''} WHERE id = :id"
        ),
        {"st": new, "id": sub["id"], **fields},
    )
    if new != sub["status"]:
        _event(db, sub["id"], sub["status"], new, user_id=user_id, hub=hub, note=note)


def _check_close(sub: Mapping[str, Any], confirm_close: int | None) -> None:
    """Refuse a complete list unless ``confirm_close`` equals the number of closures."""
    closing = sum(1 for i in sub["items"] if i["action"] == "close")
    if sub["complete_list"] and confirm_close != closing:
        raise HubError(
            "hub.import.confirm_close",
            status=409,
            count=closing,
            municipality=sub["municipality_id"],
        )


def send(
    db: Session,
    settings: Settings,
    user_id: int,
    submission_id: uuid.UUID,
    confirm_close: int | None,
) -> dict[str, Any]:
    """Queue a draft for the hub (the worker sends it).

    Raises:
        HubError: If it is not a draft, has errors or no changes, a complete list is not
            confirmed with the number of closures, no hub is configured, or sync is switched off
            (``SOLIDARITYNODE_HUB_SYNC=false``: export the submission file instead).
    """
    sub = get(db, submission_id, lock=True)
    if sub["status"] != "draft":
        raise HubError("submission.not_draft", status=409, id=submission_id)
    if int(sub["report"].get("errors", 0)):
        raise HubError("submission.has_errors", status=409, id=submission_id)
    if not (sub["items"] or sub["kind"] == "parameters"):
        raise HubError("submission.nothing_to_send", status=409, id=submission_id)
    _check_close(sub, confirm_close)
    if not (settings.hub_url and settings.hub_token.get_secret_value()):
        raise HubError("submission.no_hub", status=409)
    if not settings.hub_link_enabled:
        # Nothing would send it: refuse, so it does not wait as "sent" (export it instead).
        raise HubError("submission.sync_off", status=409)
    now = datetime.now(UTC)
    _set_status(db, sub, "sent", user_id=user_id, sent_at=now, next_attempt_at=now, attempts=0)
    if settings.hub_link_enabled:
        queue_sync(db)
    return get(db, submission_id)


def withdraw(
    db: Session, settings: Settings, user_id: int, is_admin: bool, submission_id: uuid.UUID
) -> dict[str, Any]:
    """Withdraw a submission (its submitter or an administrator).

    A draft, or a submission the hub has not received yet, is withdrawn at once; one the hub
    received is withdrawn by the next sync, unless the hub has started reviewing it.

    Raises:
        HubError: If the user may not withdraw it, or it is past review.
    """
    sub = get(db, submission_id, lock=True)
    if not is_admin and sub["created_by"] != user_id:
        raise HubError("submission.only_submitter", status=403)
    if sub["withdraw_refused"]:
        raise HubError("submission.not_withdrawable", status=409, id=submission_id)
    # Not received by the hub yet (also an exported offline file that the hub has not
    # acknowledged): withdrawn here at once (maintainer, 2026-11-29).
    if sub["status"] == "draft" or (sub["status"] == "sent" and sub["hub_changeset_id"] is None):
        _set_status(db, sub, "withdrawn", user_id=user_id)
    elif sub["status"] in ("received", "pending_review") or sub["status"] == "sent":
        db.execute(
            text("UPDATE submissions SET withdraw_requested = true WHERE id = :i"),
            {"i": submission_id},
        )
        _event(
            db,
            submission_id,
            sub["status"],
            sub["status"],
            user_id=user_id,
            note=msg("submission.withdraw_requested"),
        )
        if settings.hub_link_enabled:
            queue_sync(db)
    else:
        raise HubError("submission.not_withdrawable", status=409, id=submission_id)
    return get(db, submission_id)


def payload(db: Session, sub: Row) -> dict[str, Any]:
    """Return exactly what is sent to the hub: sanitised rows, changeset basis, pseudonym.

    Everything that leaves the installation, online or as a file, comes from here.

    Raises:
        HubError: If a row of a submission of kind ``parameters`` is computed from operation
            data, in its override set or since then (ADR 0014 A10): nothing of it is sent.
    """
    role = db.execute(
        text("SELECT role FROM users WHERE id = :u"), {"u": sub["created_by"]}
    ).scalar_one_or_none()
    who = {
        "submitted_by": pseudonym(db, int(sub["created_by"])),
        "submitter_role": "admin" if role == "admin" else "analyst",
    }
    if sub["kind"] == "parameters":
        local = _operation_keys(db, sub["package_id"]) | {
            key_of(o.kind, o.row)
            for o in override_rows(db, sub["package_id"], sub["override_set"])
            if o.from_operation_data
        }
        if any(_proposal_key(p) in local for p in sub["rows"]):
            raise HubError("submission.operation_data", status=409, id=sub["id"])
        # Again here: a value may have been marked after the submission was made.
        private = _private_sources(db, sub["package_id"])
        return {
            "kind": "parameters",
            "id": str(sub["id"]),
            "study_area_id": sub["package_id"],
            "base_package_version": sub["base_package_version"],
            "comment": sub["comment"],
            **who,
            "rows": [{**p, "source": ""} if p.get("source") in private else p for p in sub["rows"]],
        }
    based_on = {
        str(i["facility_id"]): {
            k: v for k, v in (i["before"] or {}).items() if k not in ("facility_id", "valid_to")
        }
        for i in sub["items"]
        if i["action"] in ("update", "close") and i.get("facility_id") and i.get("before")
    }
    return {
        "id": str(sub["id"]),
        "municipality_id": sub["municipality_id"],
        "base_package_version": sub["base_package_version"],
        "file_name": sub["file_name"] or "",
        "comment": sub["comment"],
        "complete_list": bool(sub["complete_list"]),
        "is_correction": bool(sub["is_correction"]),
        **who,
        "rows": sub["rows"],
        "based_on": based_on,
    }


def export_offline(
    db: Session,
    settings: Settings,
    user_id: int,
    submission_id: uuid.UUID,
    confirm_close: int | None = None,
) -> tuple[bytes, str]:
    """Return the offline submission file of a draft (or of one already exported).

    The archive holds ``submission.json`` (the same content as an online submission),
    ``manifest.json`` (installation id, SHA-256) and ``signature.txt`` (HMAC-SHA256 with the
    key derived from the installation token, ADR 0014 A2–A3).

    Raises:
        HubError: Without a token or installation id, for a submission past ``sent``, or
            when a draft complete list is not confirmed with the number of closures (as
            :func:`send`).
    """
    sub = get(db, submission_id, lock=True)
    if sub["status"] not in ("draft", "sent") or (sub["status"] == "sent" and not sub["offline"]):
        raise HubError("submission.not_draft", status=409, id=submission_id)
    if int(sub["report"].get("errors", 0)):
        raise HubError("submission.has_errors", status=409, id=submission_id)
    if not (sub["items"] or sub["kind"] == "parameters"):
        raise HubError("submission.nothing_to_send", status=409, id=submission_id)
    if sub["status"] == "draft":
        _check_close(sub, confirm_close)
    token = settings.hub_token.get_secret_value()
    # The token carries the installation id: no earlier contact with the hub is needed (A3).
    installation = installation_id_of(token)
    if not token or installation is None:
        raise HubError("submission.no_token", status=409)
    body = json.dumps(payload(db, sub), sort_keys=True).encode()
    signature = hmac.new(bytes.fromhex(offline_key(token)), body, hashlib.sha256).hexdigest()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("submission.json", body)
        archive.writestr(
            "manifest.json",
            json.dumps(
                {
                    "installation_id": str(installation),
                    "sha256": hashlib.sha256(body).hexdigest(),
                    "format": "solidaritynode-submission",
                    "version": 1,
                },
                sort_keys=True,
            ),
        )
        archive.writestr("signature.txt", signature)
    if sub["status"] == "draft":
        _set_status(db, sub, "sent", user_id=user_id, sent_at=datetime.now(UTC), offline=True)
    return buffer.getvalue(), f"submission-{submission_id}.zip"


# --- Connection state and downloads -------------------------------------------------------------


def hub_link(db: Session, settings: Settings) -> dict[str, Any]:
    """Return the hub connection as stored by the last sync (never the token)."""
    row = dict(db.execute(text("SELECT * FROM hub_link WHERE id = 1")).mappings().one())
    active = db.scalar(select(DataVersion).where(DataVersion.active))
    imported = {
        str(v)
        for (v,) in db.execute(
            text("SELECT version FROM data_versions WHERE package_id = :p"),
            {"p": row["study_area_id"] or ""},
        )
    }
    newer = [
        p
        for p in row["packages"]
        if p["version"] not in imported
        and (
            active is None
            or active.package_id != row["study_area_id"]
            or _semver(p["version"]) > _semver(active.version)
        )
    ]
    downloads = [
        dict(d)
        for d in db.execute(
            text(
                "SELECT d.id, d.version, d.status, d.staging_id, d.error, d.requested_at, "
                "u.name AS requested_by FROM hub_downloads d "
                "LEFT JOIN users u ON u.id = d.requested_by ORDER BY d.requested_at DESC LIMIT 20"
            )
        ).mappings()
    ]
    return {
        "configured": bool(settings.hub_url),
        "hub_url": settings.hub_url,
        "token_present": bool(settings.hub_token.get_secret_value()),
        "sync_enabled": settings.hub_link_enabled,
        "sync_seconds": settings.hub_sync_seconds,
        "installation_id": row.get("installation_id"),
        "installation_name": row["installation_name"],
        "study_area_id": row["study_area_id"],
        "last_sync_at": row["last_sync_at"],
        "last_contact_at": row["last_contact_at"],
        "last_error": row["last_error"],
        "packages": row["packages"],
        "active_version": active.version if active else None,
        "new_versions": newer,
        "downloads": downloads,
    }


def _semver(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split("."))


def request_download(db: Session, user_id: int, version: str) -> uuid.UUID:
    """Queue the download of a package version listed by the hub (administrators).

    Raises:
        HubError: If the hub has not listed that version.
    """
    packages = db.execute(text("SELECT packages FROM hub_link WHERE id = 1")).scalar_one()
    if not any(p["version"] == version for p in packages):
        raise HubError("submission.no_such_version", status=404, version=version)
    download_id = uuid.uuid4()
    job_id = PostgresJobRunner(db).submit(DOWNLOAD_JOB_KIND, {"download_id": str(download_id)})
    db.execute(
        text(
            "INSERT INTO hub_downloads (id, version, status, job_id, requested_by) "
            "VALUES (:i, :v, 'queued', CAST(:j AS uuid), :u)"
        ),
        {"i": download_id, "v": version, "j": job_id, "u": user_id},
    )
    return download_id


def mark_imported(db: Session) -> int:
    """Mark published submissions as imported once their version (or a later one) is here."""
    study_area = db.execute(text("SELECT study_area_id FROM hub_link WHERE id = 1")).scalar_one()
    versions = sorted(
        (
            str(v)
            for (v,) in db.execute(
                text("SELECT version FROM data_versions WHERE package_id = :p"),
                {"p": study_area or ""},
            )
        ),
        key=_semver,
    )
    count = 0
    for sub in db.execute(
        text("SELECT * FROM submissions WHERE status = 'published' AND published_in IS NOT NULL")
    ).mappings():
        later = [v for v in versions if _semver(v) >= _semver(sub["published_in"])]
        if later:
            _set_status(db, sub, "imported", imported_in=later[0])
            count += 1
    return count


# --- The worker jobs ----------------------------------------------------------------------------


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(BACKOFF_FIRST_S * 2 ** max(attempts - 1, 0), BACKOFF_MAX_S))


def _apply(db: Session, sub: Row, remote: Mapping[str, Any]) -> None:
    """Store the hub's view of a submission and the transitions it implies."""
    state = str(remote["state"])
    db.execute(
        text(
            "UPDATE submissions SET hub_changeset_id = :c, hub_comment = :m, "
            "hub_decided_at = :d, hub_conflicts = CAST(:x AS jsonb), last_error = NULL, "
            "withdraw_requested = CASE WHEN :st IN ('withdrawn', 'rejected', "
            "'rejected_by_validation') THEN false ELSE withdraw_requested END, "
            "updated_at = now() WHERE id = :i"
        ),
        {
            "c": remote["changeset_id"],
            "m": remote.get("comment") or None,
            "d": remote.get("decided_at"),
            "x": jsonb(remote.get("conflicts") or []),
            "st": state,
            "i": sub["id"],
        },
    )
    status = str(sub["status"])
    if status == "sent":
        _set_status(db, {"id": sub["id"], "status": status}, "received", hub="hub")
        status = "received"
    if status in ("published", "imported") or state == status:
        return
    _set_status(
        db,
        {"id": sub["id"], "status": status},
        state,
        hub=str(remote.get("decided_by") or "hub"),
        note=str(remote.get("comment") or ""),
    )


def _record_link(db: Session, **fields: object) -> None:
    assignments = ", ".join(
        f"{k} = CAST(:{k} AS jsonb)" if k == "packages" else f"{k} = :{k}" for k in fields
    )
    db.execute(text(f"UPDATE hub_link SET {assignments}, updated_at = now() WHERE id = 1"), fields)


def _one_by_one(db: Session, where: str, params: Mapping[str, Any] | None = None) -> Iterator[Row]:
    """The submissions that match ``where``, each locked alone and committed when it is done.

    A save locks several submissions (:func:`_keep_local`). The sync never waits for one while it
    holds another, so the two cannot block each other, and a save waits for one submission at
    most, not for the whole sync. A submission that no longer matches when its turn comes is left
    out.
    """
    ids = db.scalars(
        text(f"SELECT id FROM submissions WHERE {where} ORDER BY sent_at, id"), params or {}
    ).all()
    db.commit()
    for submission_id in ids:
        sub = (
            db.execute(
                text(f"SELECT * FROM submissions WHERE id = :id AND ({where}) FOR UPDATE"),
                {**(params or {}), "id": submission_id},
            )
            .mappings()
            .one_or_none()
        )
        if sub is not None:
            yield sub
        db.commit()


_DUE = (
    "status = 'sent' AND NOT offline AND NOT withdraw_requested AND hub_changeset_id IS NULL "
    "AND (next_attempt_at IS NULL OR next_attempt_at <= now())"
)


def _ask_what_the_hub_has(db: Session, client: HubClient) -> None:
    """Settle withdrawals of submissions whose reply never came: does the hub have them?

    One it has gets the hub's status, and its withdrawal is then asked for like any other; one it
    does not have is withdrawn here.
    """
    for sub in _one_by_one(db, "withdraw_requested AND hub_changeset_id IS NULL"):
        code, found = client.call(
            "GET", "/hub/installation/submissions", params={"ids": [str(sub["id"])]}
        )
        if code != 200:
            continue
        if found:
            _apply(db, sub, found[0])
        else:
            note = msg("submission.now_local_only")
            _set_status(db, sub, "withdrawn", note=note, withdraw_requested=False)


def _unreachable(db: Session, error: str) -> None:
    now = datetime.now(UTC)
    for sub in _one_by_one(db, _DUE):
        attempts = int(sub["attempts"]) + 1
        db.execute(
            text(
                "UPDATE submissions SET attempts = :a, next_attempt_at = :n, last_error = :e "
                "WHERE id = :i"
            ),
            {"a": attempts, "n": now + _backoff(attempts), "e": error, "i": sub["id"]},
        )
    _record_link(db, last_sync_at=now, last_error=error)


def sync(db: Session, settings: Settings, client: HubClient, ctx: JobContext | None = None) -> None:
    """One synchronisation with the hub: sends, withdrawals, statuses, packages, imports.

    If the hub cannot be reached at any point, the submissions still due get their next try
    (exponential backoff) and the error is recorded; nothing is lost and nothing is sent twice
    (the hub is idempotent by submission id).
    """
    try:
        _sync(db, client, ctx)
    except HubUnreachableError as exc:
        db.commit()  # release the submission it stopped at
        _unreachable(db, msg("submission.hub_unreachable", detail=str(exc)))


def _sync(db: Session, client: HubClient, ctx: JobContext | None) -> None:
    def step(fraction: float) -> None:
        if ctx is not None:
            ctx.progress(fraction)

    now = datetime.now(UTC)
    status, me = client.call("GET", "/hub/installation/me")
    if status != 200:
        _unreachable(db, msg("submission.hub_refused", status=status))
        return
    _record_link(
        db,
        last_sync_at=now,
        last_contact_at=now,
        last_error=None,
        installation_id=me["installation_id"],
        installation_name=me["installation"],
        study_area_id=me["study_area_id"],
        packages=jsonb(me["packages"]),
    )
    step(0.2)
    for sub in _one_by_one(db, _DUE):
        try:
            content = payload(db, sub)
        except HubError as exc:  # a value from operation data: it stays here
            _request_withdrawal(db, sub, str(exc))
            continue
        code, body = client.call("POST", "/hub/installation/submissions", content)
        if code == 200:
            _apply(db, sub, body)
        elif code in (400, 403, 404, 409, 413, 422):
            detail = body.get("detail") if isinstance(body, dict) else str(body)
            _set_status(
                db,
                sub,
                "rejected_by_validation",
                hub="hub",
                note=str(detail),
                hub_comment=str(detail),
            )
        else:
            attempts = int(sub["attempts"]) + 1
            db.execute(
                text(
                    "UPDATE submissions SET attempts = :a, next_attempt_at = :n, "
                    "last_error = :e WHERE id = :i"
                ),
                {
                    "a": attempts,
                    "n": now + _backoff(attempts),
                    "e": msg("submission.hub_refused", status=code),
                    "i": sub["id"],
                },
            )
    step(0.5)
    _ask_what_the_hub_has(db, client)
    for sub in _one_by_one(db, "withdraw_requested AND hub_changeset_id IS NOT NULL"):
        code, body = client.call("POST", f"/hub/installation/submissions/{sub['id']}/withdraw")
        if code == 200:
            _apply(db, sub, body)
        elif code == 409:
            db.execute(
                text("UPDATE submissions SET withdraw_requested = false WHERE id = :i"),
                {"i": sub["id"]},
            )
            _event(
                db,
                sub["id"],
                sub["status"],
                sub["status"],
                hub="hub",
                note=msg("submission.withdraw_refused"),
            )
    step(0.7)
    waiting = "status = ANY(:s) AND (hub_changeset_id IS NOT NULL OR offline)"
    polled = db.scalars(
        text(f"SELECT id FROM submissions WHERE {waiting}"), {"s": list(POLLED)}
    ).all()
    # The hub answers for at most POLL_PAGE ids at a time: ask page by page.
    for start in range(0, len(polled), POLL_PAGE):
        page = polled[start : start + POLL_PAGE]
        code, remote = client.call(
            "GET", "/hub/installation/submissions", params={"ids": [str(i) for i in page]}
        )
        if code != 200:
            _record_link(db, last_error=msg("submission.hub_refused", status=code))
            continue
        by_id = {r["id"]: r for r in remote}
        here = {"s": list(POLLED), "page": page}
        for sub in _one_by_one(db, f"id = ANY(:page) AND {waiting}", here):
            if str(sub["id"]) in by_id:
                _apply(db, sub, by_id[str(sub["id"])])
    step(0.85)
    for sub in _one_by_one(db, "status = 'approved'"):
        ids = "parameter_submission_ids" if sub["kind"] == "parameters" else "changeset_ids"
        version = next(
            (p["version"] for p in me["packages"] if sub["hub_changeset_id"] in p.get(ids, [])),
            None,
        )
        if version:
            _set_status(db, sub, "published", hub="hub", published_in=version)
    mark_imported(db)
    step(0.95)


def run_sync(
    engine: Engine, settings: Settings, ctx: JobContext, payload_: Mapping[str, Any]
) -> None:
    """Worker handler of ``hub_sync``: at most one runs at a time (advisory lock)."""
    if not settings.hub_link_enabled:
        return
    with engine.connect() as lock:
        if not lock.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": SYNC_LOCK}).scalar():
            return
        try:
            with Session(engine) as db:
                sync(db, settings, HubClient(settings), ctx)
                db.commit()
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": SYNC_LOCK})
            lock.commit()


def queue_sync_periodic(engine: Engine) -> None:
    """The worker's periodic tick (ADR 0006, 0014 A5): queue a sync unless one is pending."""
    with Session(engine) as db:
        if queue_sync(db):
            db.commit()


def run_download(
    engine: Engine, settings: Settings, ctx: JobContext, payload_: Mapping[str, Any]
) -> None:
    """Worker handler of ``hub_download``: fetch a package and check its SHA-256."""
    download_id = uuid.UUID(str(payload_["download_id"]))
    with Session(engine) as db:
        row = (
            db.execute(text("SELECT * FROM hub_downloads WHERE id = :i"), {"i": download_id})
            .mappings()
            .one()
        )
        packages = db.execute(text("SELECT packages FROM hub_link WHERE id = 1")).scalar_one()
        expected = next((p for p in packages if p["version"] == row["version"]), None)
        error: str | None = None
        staging_id: str | None = None
        digest: str | None = None
        try:
            if expected is None:
                raise HubError("submission.no_such_version", version=row["version"])
            ctx.progress(0.1)
            code, body = HubClient(settings).call(
                "GET", f"/hub/installation/packages/{row['version']}/download"
            )
            if code != 200 or not isinstance(body, bytes):
                # Not a HubError: its ``status`` is the HTTP status to answer, not a message value.
                error = msg("submission.hub_refused", status=code)
            else:
                digest = hashlib.sha256(body).hexdigest()
                if digest != expected["archive_sha256"]:
                    raise HubError("submission.checksum_mismatch", version=row["version"])
                staging_id = stage_upload(settings, body)
        except (HubError, HubUnreachableError) as exc:
            error = (
                str(exc)
                if isinstance(exc, HubError)
                else msg("submission.hub_unreachable", detail=str(exc))
            )
        except Exception as exc:
            db.rollback()
            error = msg("submission.download_failed", detail=f"{type(exc).__name__}: {exc}")
        db.execute(
            text(
                "UPDATE hub_downloads SET status = :s, staging_id = :st, sha256 = :d, error = :e "
                "WHERE id = :i"
            ),
            {
                "s": "failed" if error else "done",
                "st": staging_id,
                "d": digest,
                "e": error,
                "i": download_id,
            },
        )
        db.commit()
