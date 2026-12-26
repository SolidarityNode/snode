"""Parameter set of a study area in the hub (ADR 0021, schema 2.1; #121, DP-006).

A hub administrator uploads ``values.csv`` and ``services.csv`` for a study area, with the
source the rows cite (name, version, licence, attribution). The files are read and checked by
the installation's own code (:func:`solidaritynode_backend.services.packages.parse_csv` and
:func:`solidaritynode_backend.services.parameter_set.check_parameter_set`), so a set the hub
accepts is a set the installation accepts.

**Sources.** Every row's ``source`` is the name of the upload's source or of a hub source a
package cites (boundaries, spatial units, network, population, groups, services, public
transport). The upload's source goes into the package manifest's ``sources``.

**Rows naming what the package does not have.** A row whose ``facility_id`` or ``area_id`` is
not in the study area's package today is listed with its line; the administrator chooses which
of them to keep. Kept rows are stored, and a package carries them only once the facility or area
is in it; the package preview lists the rows left out. The rest of the file is checked as usual.

**Versions.** Each saved set is a new version (1, 2, …) that is never changed. A package carries
the latest version; its preview shows what changed in the set since the previous package.

**Buffer time limit.** The set also gives the time limit of the study area's ``travel_time``
buffer, the largest upper value of its walking and car ``T₀`` (OQ-28; #307): :func:`buffer_limit`.
:func:`base_steps_below` names the municipalities whose base step loaded a smaller area (#368).
"""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
from collections.abc import Collection, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from solidaritynode_backend.config import Settings
from solidaritynode_backend.services.hub.common import HubError, jsonb
from solidaritynode_backend.services.hub.sources import latest_sources, source_path
from solidaritynode_backend.services.packages import PackageError, parse_csv
from solidaritynode_backend.services.parameter_set import (
    KEY_COLUMNS,
    SERVICE_COLUMNS,
    VALUE_COLUMNS,
    ParameterSetError,
    buffer_t0_upper,
    check_parameter_set,
    summary_dict,
)

__all__ = [
    "CITED_SOURCE_TYPES",
    "PackageParameters",
    "ParameterSetSource",
    "base_steps_below",
    "buffer_limit",
    "check_upload",
    "diff_sets",
    "latest_parameter_set",
    "list_parameter_sets",
    "package_parameters",
    "save_upload",
]

CITED_SOURCE_TYPES = (
    "boundaries",
    "spatial_units",
    "network",
    "population",
    "groups",
    "services",
    "transit",
)
"""Hub sources a package cites in its manifest, so parameter rows may name them too."""
SOURCE_LAYER_TYPE = "parameters"
"""``layer_type`` of the parameter set's source in the package manifest."""
VALUES_FILE = "parameters/values.csv"
SERVICES_FILE = "parameters/services.csv"
_LOOSE_KEYS = ("facility_id", "area_id")
"""Key columns whose ids may be absent from the package today (kept rows wait for them)."""
_ROW_FIELDS = ("family", "low", "most_likely", "high", "alpha", "beta", "median", "gsd", "value")


@dataclass(frozen=True)
class ParameterSetSource:
    """The source an uploaded parameter set cites (as for a registered hub source)."""

    name: str
    version: str
    licence: str
    attribution: str

    def check(self) -> None:
        """Refuse an empty field.

        Raises:
            HubError: Naming the field.
        """
        for name in ("name", "version", "licence", "attribution"):
            if not str(getattr(self, name)).strip():
                raise HubError("hub.source.field_required", field=f"source {name}")

    def as_dict(self) -> dict[str, str]:
        """Return the stored form (and the manifest entry without ``layer_type``)."""
        return {
            "name": self.name.strip(),
            "version": self.version.strip(),
            "licence": self.licence.strip(),
            "attribution": self.attribution.strip(),
        }


@dataclass(frozen=True)
class _Ids:
    """Ids a package of the study area holds today."""

    groups: frozenset[str]
    services: frozenset[str]
    areas: frozenset[str]
    facilities: frozenset[str]
    sources: frozenset[str]


@dataclass
class PackageParameters:
    """What a package carries of a study area's parameter set."""

    parameter_set_id: int
    version: int
    files: dict[str, bytes]
    source: dict[str, str]
    left_out: list[dict[str, Any]] = field(default_factory=list)


# --- Reading and checking -------------------------------------------------------------------


def _row_label(row: Mapping[str, Any]) -> str:
    """Name a values row by its key: ``t0 mode=walk group_id=G-OLD``."""
    keys = " ".join(f"{c}={row[c]}" for c in KEY_COLUMNS if (row.get(c) or "").strip())
    return f"{row['parameter']} {keys}".strip()


def _write(columns: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> str:
    """Write rows in the package dialect (UTF-8, commas, newline ends), only ``columns``."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([(row.get(c) or "").strip() for c in columns])
    return out.getvalue()


def _read(
    values_csv: bytes, services_csv: bytes
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    try:
        values = parse_csv(values_csv, VALUES_FILE, "parameter_values")
        services = parse_csv(services_csv, SERVICES_FILE, "parameter_services")
    except PackageError as exc:
        raise HubError("hub.parameters.invalid", detail=str(exc)) from None
    for row in values:
        row.setdefault("zone_type", "")  # files made before #208 have no zone_type column
    return values, services


def _catalogue_ids(settings: Settings, source: Mapping[str, Any] | None, column: str) -> set[str]:
    if source is None:
        raise HubError("hub.parameters.no_catalogue")
    with source_path(settings, source).open(encoding="utf-8-sig", newline="") as handle:
        return {(r.get(column) or "").strip() for r in csv.DictReader(handle)}


def _package_ids(
    db: Session, settings: Settings, study_area_id: str, values: Sequence[Mapping[str, Any]]
) -> tuple[_Ids, dict[str, Any] | None, list[dict[str, Any]]]:
    """Return the ids a package with the uploaded ``values`` would hold if published today.

    Also its time limit (:func:`buffer_limit`) and :func:`base_steps_below` for that limit.
    """
    # Imported here: publish imports this module to write the layer.
    from solidaritynode_backend.services.hub import publish

    area = publish.study_area(db, settings, study_area_id)
    # A row without its numbers gives no limit here; the check of the rules then refuses it.
    with contextlib.suppress(ValueError):
        area["buffer_limit"] = buffer_limit(db, settings, area, values)
    last = publish.last_package(db, study_area_id)
    previous = {k: list(v) for k, v in (last or {}).get("feature_ids", {}).items()}
    selection = publish.package_selection(db, area, previous)
    features = selection.features
    latest = latest_sources(db)
    ids = _Ids(
        groups=frozenset(_catalogue_ids(settings, latest.get("groups"), "group_id")),
        services=frozenset(_catalogue_ids(settings, latest.get("services"), "service_id")),
        areas=frozenset(
            str(f["feature_id"])
            for layer in ("municipalities", "spatial_units")
            for f in features.get(layer, [])
        ),
        facilities=frozenset(str(f["feature_id"]) for f in features.get("facilities", [])),
        sources=frozenset(str(latest[t]["name"]) for t in CITED_SOURCE_TYPES if t in latest),
    )
    limit: dict[str, Any] | None = area["buffer_limit"]
    needed = [*selection.core, *selection.facility_municipalities]
    return ids, limit, base_steps_below(db, needed, limit)


def _unmatched(values: Sequence[Mapping[str, Any]], ids: _Ids) -> list[dict[str, Any]]:
    """Rows whose facility or area is not in the package today, with their line and reason."""
    known = {"facility_id": ids.facilities, "area_id": ids.areas}
    out = []
    for line, row in enumerate(values, start=2):
        missing = [
            {"column": c, "id": row[c].strip()}
            for c in _LOOSE_KEYS
            if (row.get(c) or "").strip() and row[c].strip() not in known[c]
        ]
        if missing:
            out.append({"line": line, "row": _row_label(row), "missing": missing})
    return out


def _check(
    values: Sequence[Mapping[str, Any]],
    services: Sequence[Mapping[str, Any]],
    ids: _Ids,
    source_name: str,
    extra_areas: Set[str] = frozenset(),
    extra_facilities: Set[str] = frozenset(),
) -> dict[str, Any] | None:
    try:
        summary = check_parameter_set(
            values,
            services,
            groups=set(ids.groups),
            package_services=set(ids.services),
            areas=set(ids.areas | extra_areas),
            facilities=set(ids.facilities | extra_facilities),
            sources={*ids.sources, source_name},
        )
    except ParameterSetError as exc:
        raise HubError("hub.parameters.invalid", detail=str(exc)) from None
    return summary_dict(summary)


def check_upload(
    db: Session,
    settings: Settings,
    study_area_id: str,
    values_csv: bytes,
    services_csv: bytes,
    source: ParameterSetSource,
) -> dict[str, Any]:
    """Check an upload without saving it (ADR 0021 rules, the installation's checks).

    Args:
        db: Hub database session.
        settings: Hub settings (storage of the catalogue sources).
        study_area_id: The study area the set is for.
        values_csv: Bytes of ``values.csv``.
        services_csv: Bytes of ``services.csv``.
        source: The source the rows cite.

    Returns:
        ``summary`` (rows, rows per parameter, placeholders), ``unmatched`` (rows naming a
        facility or area not in the package today: line, row and the missing ids), ``changes``
        (against the latest version: added, removed and changed rows), ``latest_version`` and
        ``buffer_limit`` (the buffer's time limit with this set, see :func:`buffer_limit`) and
        ``base_steps_below`` (see :func:`base_steps_below`).

    Raises:
        HubError: ``hub.parameters.invalid`` naming the file, line and rule; or a missing field.
    """
    source.check()
    values, services = _read(values_csv, services_csv)
    ids, limit, below = _package_ids(db, settings, study_area_id, values)
    unmatched = _unmatched(values, ids)
    loose = {
        c: {m["id"] for u in unmatched for m in u["missing"] if m["column"] == c}
        for c in _LOOSE_KEYS
    }
    summary = _check(
        values, services, ids, source.name.strip(), loose["area_id"], loose["facility_id"]
    )
    latest = latest_parameter_set(db, study_area_id)
    return {
        "summary": summary,
        "unmatched": unmatched,
        "changes": diff_sets(latest, values, services) if latest else None,
        "latest_version": latest["version"] if latest else None,
        "buffer_limit": limit,
        "base_steps_below": below,
    }


def save_upload(
    db: Session,
    settings: Settings,
    study_area_id: str,
    values_csv: bytes,
    services_csv: bytes,
    source: ParameterSetSource,
    keep_lines: Iterable[int],
    comment: str,
    user_id: int | None,
) -> dict[str, Any]:
    """Check an upload again and store it as the study area's next parameter set version.

    Rows listed as unmatched by :func:`check_upload` are stored only if their line is in
    ``keep_lines``; the others are dropped. The stored files hold the ADR 0021 columns in the
    upload's row order.

    Returns:
        The stored version (as :func:`list_parameter_sets` gives it).

    Raises:
        HubError: As :func:`check_upload`; ``hub.parameters.unchanged`` when the set equals the
            latest version.
    """
    checked = check_upload(db, settings, study_area_id, values_csv, services_csv, source)
    values, services = _read(values_csv, services_csv)
    keep = set(keep_lines)
    unmatched = {u["line"]: u for u in checked["unmatched"]}
    kept_rows = [
        row for line, row in enumerate(values, start=2) if line not in unmatched or line in keep
    ]
    kept_unmatched = [u for line, u in sorted(unmatched.items()) if line in keep]
    values_text = _write(VALUE_COLUMNS, kept_rows)
    services_text = _write(SERVICE_COLUMNS, services)
    stored_source = source.as_dict()
    sha = hashlib.sha256(
        jsonb({"values": values_text, "services": services_text, "source": stored_source}).encode()
    ).hexdigest()
    latest = latest_parameter_set(db, study_area_id)
    if latest is not None and latest["sha256"] == sha:
        raise HubError("hub.parameters.unchanged", status=409, version=latest["version"])
    version = (latest["version"] if latest else 0) + 1
    db.execute(
        text(
            "INSERT INTO hub_parameter_sets (study_area_id, version, values_csv, services_csv, "
            "source, kept_unmatched, sha256, comment, uploaded_by) VALUES (:s, :v, :vc, :sc, "
            "CAST(:src AS jsonb), CAST(:k AS jsonb), :h, :c, :u)"
        ),
        {
            "s": study_area_id,
            "v": version,
            "vc": values_text,
            "sc": services_text,
            "src": jsonb(stored_source),
            "k": jsonb(kept_unmatched),
            "h": sha,
            "c": comment.strip(),
            "u": user_id,
        },
    )
    return next(p for p in list_parameter_sets(db, study_area_id) if p["version"] == version)


# --- Versions and their differences ---------------------------------------------------------


def _stored_rows(stored: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return _read(str(stored["values_csv"]).encode(), str(stored["services_csv"]).encode())


def _sets(
    db: Session, study_area_id: str, where: str = "", params: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    return [
        dict(r)
        for r in db.execute(
            text(
                "SELECT p.*, u.name AS uploaded_by_name FROM hub_parameter_sets p "
                "LEFT JOIN users u ON u.id = p.uploaded_by "
                f"WHERE p.study_area_id = :s {where} ORDER BY p.version"
            ),
            {"s": study_area_id, **(params or {})},
        ).mappings()
    ]


def latest_parameter_set(db: Session, study_area_id: str) -> dict[str, Any] | None:
    """Return the latest stored version of a study area's parameter set (``None``: none yet)."""
    rows = _sets(db, study_area_id)
    return rows[-1] if rows else None


def _parameter_set_by_id(db: Session, parameter_set_id: int) -> dict[str, Any]:
    return dict(
        db.execute(text("SELECT * FROM hub_parameter_sets WHERE id = :i"), {"i": parameter_set_id})
        .mappings()
        .one()
    )


def diff_sets(
    before: Mapping[str, Any] | None,
    values: Sequence[Mapping[str, Any]],
    services: Sequence[Mapping[str, Any]],
    source: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare rows with a stored version: what a new version adds, removes or changes.

    Values rows are matched by their key (parameter and key columns), service rows by
    ``service_id``; a row changes when its family, numbers, unit, source, source level or note
    change (or, for a service, any column).

    Returns:
        ``added``, ``removed`` and ``changed`` (row labels, for example
        ``t0 mode=walk group_id=G-OLD`` or ``service S-HC``) and ``source_changed``.
    """
    old_values, old_services = _stored_rows(before) if before else ([], [])

    def by_key(rows: Iterable[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
        return {_row_label(r): r for r in rows}

    def by_service(rows: Iterable[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
        return {f"service {r['service_id']}": r for r in rows}

    compared = (*_ROW_FIELDS, "unit", "source", "source_level", "note")
    added: list[str] = []
    removed: list[str] = []
    changed: list[str] = []
    for new, old, columns in (
        (by_key(values), by_key(old_values), compared),
        (by_service(services), by_service(old_services), SERVICE_COLUMNS),
    ):
        added += [k for k in new if k not in old]
        removed += [k for k in old if k not in new]
        changed += [
            k
            for k in new
            if k in old
            and any((new[k].get(c) or "").strip() != (old[k].get(c) or "").strip() for c in columns)
        ]
    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "source_changed": before is not None
        and source is not None
        and dict(before["source"]) != dict(source),
    }


def list_parameter_sets(db: Session, study_area_id: str) -> list[dict[str, Any]]:
    """Every version of a study area's parameter set, newest first, with its changes.

    Each entry has ``version``, ``source``, ``sha256``, ``comment``, ``uploaded_at``,
    ``uploaded_by_name``, ``summary`` (rows and rows per parameter), ``kept_unmatched`` (rows
    kept although their facility or area was not in the package) and ``changes`` (against the
    previous version; ``None`` for version 1).
    """
    out = []
    previous: dict[str, Any] | None = None
    for row in _sets(db, study_area_id):
        values, services = _stored_rows(row)
        per_parameter: dict[str, int] = {}
        for v in values:
            per_parameter[v["parameter"]] = per_parameter.get(v["parameter"], 0) + 1
        out.append(
            {
                "id": row["id"],
                "version": row["version"],
                "source": row["source"],
                "sha256": row["sha256"],
                "comment": row["comment"],
                "uploaded_at": row["uploaded_at"],
                "uploaded_by_name": row["uploaded_by_name"],
                "summary": {
                    "values": len(values),
                    "services": len(services),
                    "per_parameter": dict(sorted(per_parameter.items())),
                    "placeholders": sum(
                        "placeholder" in (v.get("note") or "").lower() for v in values
                    ),
                },
                "kept_unmatched": row["kept_unmatched"],
                "changes": diff_sets(previous, values, services, row["source"])
                if previous
                else None,
            }
        )
        previous = row
    return list(reversed(out))


# --- Buffer time limit ----------------------------------------------------------------------


def buffer_limit(
    db: Session,
    settings: Settings,
    area: Mapping[str, Any],
    upload: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """The time limit of a study area's ``travel_time`` buffer and where it comes from.

    In this order: the study area's own ``buffer_time_limit_min``; the largest
    upper value of the walking and car ``T₀``, of residents and staff, in the latest version of its
    parameter set; the hub setting
    ``hub_buffer_time_limit_min`` (OQ-28 decision 1, Spec 01 R2; #307). When one of these ``T₀``
    has no upper value (lognormal), the limit is the larger of the hub setting and the largest
    upper value of the others.

    Args:
        db: Hub database session.
        settings: Hub settings (the default limit).
        area: The study area's row.
        upload: Values rows of a set not saved yet; they stand for the next version.

    Returns:
        ``limit_min`` (minutes), ``source`` (``study_area``, ``parameter_set`` or
        ``hub_setting``), ``parameter_set_version`` (the version read, if any) and ``fallback``
        (why the hub setting counts too: ``no_upper_bound`` or ``no_t0``); ``None`` for the
        other buffer rules.
    """
    if area["buffer_rule"] != "travel_time":
        return None
    out: dict[str, Any] = {"parameter_set_version": None, "fallback": None}
    if area["buffer_time_limit_min"] is not None:
        return {**out, "limit_min": float(area["buffer_time_limit_min"]), "source": "study_area"}
    latest = latest_parameter_set(db, str(area["id"]))
    values = upload
    if values is None and latest is not None:
        values = _stored_rows(latest)[0]
    if values is not None:
        out["parameter_set_version"] = (latest["version"] if latest else 0) + (upload is not None)
        limit, out["fallback"] = buffer_t0_upper(values)
        bounded = out["fallback"] is None
        if limit is not None and (bounded or limit > settings.hub_buffer_time_limit_min):
            return {**out, "limit_min": limit, "source": "parameter_set"}
    return {**out, "limit_min": settings.hub_buffer_time_limit_min, "source": "hub_setting"}


def base_steps_below(
    db: Session, municipalities: Collection[str], limit: Mapping[str, Any] | None
) -> list[dict[str, Any]]:
    """Municipalities whose base step ran with a smaller time limit than the buffer's.

    The base step loads the area around a municipality for the hub setting of its day (DP-003).
    When the buffer's limit is larger, neighbours between the two may be missing from the hub
    (OQ-28 decision 1; #368). That holds for the core municipalities, whose base step brings the
    facilities, and for those of the buffer's facilities, whose base step brings the units that
    compete for them (DP-003 step 2; #399). The limit compared is that of the municipality's
    **latest** succeeded base step, read from its processing record, so the setting can change
    meanwhile.

    Args:
        db: Hub database session.
        municipalities: The core municipalities and those with a facility in the buffer.
        limit: The limit in use (:func:`buffer_limit`); ``None`` for the other buffer rules.

    Returns:
        ``municipality_id`` and ``limit_min`` (minutes) of each such municipality, by id;
        ``limit_min`` is ``None`` when its base step ran with another buffer rule, so with no
        time limit. Empty when nothing is missing or ``limit`` is ``None``.
    """
    if limit is None:
        return []
    ran = {
        str(m): None if minutes is None else float(minutes)
        for m, minutes in db.execute(
            text(
                "SELECT DISTINCT ON (municipality_id) municipality_id, "
                "parameters->>'buffer_time_limit_min' FROM hub_processing_records "
                "WHERE kind = 'onboarding_base' AND status = 'succeeded' "
                "AND municipality_id = ANY(:m) "
                "ORDER BY municipality_id, finished_at DESC, id DESC"
            ),
            {"m": list(municipalities)},
        )
    }
    out = []
    for municipality in sorted(municipalities):
        minutes = ran.get(municipality)
        if minutes is None or minutes < limit["limit_min"]:
            out.append({"municipality_id": municipality, "limit_min": minutes})
    return out


# --- Package assembly -----------------------------------------------------------------------


def package_parameters(
    db: Session,
    study_area_id: str,
    areas: Set[str],
    facilities: Set[str],
) -> PackageParameters | None:
    """The ``parameters/`` layer of the next package of a study area (``None`` without a set).

    Rows naming a facility or area not in ``areas`` / ``facilities`` (the package's ids) are
    left out and listed; the files are written in the package dialect, so the same set and the
    same ids give the same bytes.
    """
    stored = latest_parameter_set(db, study_area_id)
    if stored is None:
        return None
    values, services = _stored_rows(stored)
    known = {"facility_id": facilities, "area_id": areas}
    kept: list[dict[str, Any]] = []
    left_out: list[dict[str, Any]] = []
    for row in values:
        missing = [
            {"column": c, "id": row[c].strip()}
            for c in _LOOSE_KEYS
            if (row.get(c) or "").strip() and row[c].strip() not in known[c]
        ]
        if missing:
            left_out.append({"row": _row_label(row), "missing": missing})
        else:
            kept.append(row)
    return PackageParameters(
        parameter_set_id=int(stored["id"]),
        version=int(stored["version"]),
        files={
            VALUES_FILE: _write(VALUE_COLUMNS, kept).encode(),
            SERVICES_FILE: _write(SERVICE_COLUMNS, services).encode(),
        },
        source=dict(stored["source"]),
        left_out=left_out,
    )


def package_changes(
    db: Session, study_area_id: str, last_parameter_set_id: int | None
) -> dict[str, Any] | None:
    """What the next package changes in the parameter set against the last package.

    Returns:
        ``None`` when the latest version is the one the last package carries (or there is
        none); otherwise ``version``, ``previous_version`` and the :func:`diff_sets` changes.
    """
    latest = latest_parameter_set(db, study_area_id)
    if latest is None or latest["id"] == last_parameter_set_id:
        return None
    before = _parameter_set_by_id(db, last_parameter_set_id) if last_parameter_set_id else None
    values, services = _stored_rows(latest)
    return {
        "version": latest["version"],
        "previous_version": before["version"] if before else None,
        **diff_sets(before, values, services, latest["source"]),
    }
