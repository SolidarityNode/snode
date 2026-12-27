"""Local overrides of the parameter set in an installation (ADR 0021; #120).

An installation may replace any row of the package's parameter set, or add a more specific one,
without changing the package. Overrides are kept as **override sets**: each save creates an
immutable version ``N = 1, 2, …`` per package id, with who saved it and when (as scenario
versions, ADR 0016). The **effective parameter set** of a data version is its package rows plus
the override rows of set ``N``; its version is ``<package_id> <version>+local.<N>`` (``+local.0``
without overrides) and its hash covers what is drawn, not the source, level, note or unit.

Each override row stores the SHA-256 of the package row it replaced when it was saved (``None``
when it added a key). After a new package version the platform lists the overrides whose package
row changed or disappeared, and those whose key no longer resolves (they do not apply). The
latter stay in later sets as they were saved, until a person removes them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from solidaritynode_backend.orm import DataVersion, ParameterOverrideRow, ParameterOverrideSet
from solidaritynode_backend.services.parameter_set import (
    ALL,
    COMPONENTS,
    KEY_COLUMNS,
    MODES,
    PARAMETERS,
    SERVICE_COLUMNS,
    VALUE_COLUMNS,
    ZONE_TYPES,
    ParameterSetError,
    check_parameter_set,
    parameter_set_sha256,
)

__all__ = [
    "Effective",
    "OverrideRow",
    "Reconciled",
    "effective_set",
    "known_ids",
    "latest_set",
    "override_rows",
    "reconcile",
    "resolves",
    "row_sha256",
    "save_override_set",
    "validate_overrides",
]

Kind = Literal["values", "services"]
_PRODUCTIVITY_UNIT = {
    "places": "service units per place",
    "staff_hours": "service units per staff hour",
    "opening_hours": "service units per opening hour",
}


def as_text(value: object) -> str:
    """A stored value as the text of a CSV cell (``None`` → ``""``, ``20.0`` → ``"20"``)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _row(columns: Sequence[str], properties: Mapping[str, Any]) -> dict[str, str]:
    return {c: as_text(properties.get(c)) for c in columns}


def key_of(kind: Kind, row: Mapping[str, str]) -> tuple[str, ...]:
    """The key a row replaces: the parameter and its key columns, or the service id."""
    if kind == "services":
        return ("services", row["service_id"])
    return ("values", row["parameter"], *(row[c] for c in KEY_COLUMNS))


def row_sha256(kind: Kind, row: Mapping[str, str]) -> str:
    """SHA-256 of what one row makes the sampler draw (ADR 0021: not source, level, note, unit)."""
    return parameter_set_sha256([row], []) if kind == "values" else parameter_set_sha256([], [row])


@dataclass(frozen=True)
class OverrideRow:
    """One row of an override set, with what it replaced when it was saved.

    ``source`` is where a service configuration comes from; a values row has its own column.
    """

    kind: Kind
    row: dict[str, str]
    replaces_sha256: str | None = None
    from_operation_data: bool = False
    source: str = ""


@dataclass(frozen=True)
class Effective:
    """The effective parameter set of a data version (ADR 0021 "Local overrides").

    Attributes:
        values: Rows of ``values.csv`` in use: the package rows, each replaced by an override with
            the same key, plus the overrides that add a key.
        services: Rows of ``services.csv`` in use, likewise.
        override_set: ``N``, the override set applied (``0`` for none).
        version: ``<package_id> <version>+local.<N>``.
        sha256: The hash over what is drawn (:func:`parameter_set_sha256`).
        overridden: Keys replaced or added by an override.
        unresolved: Overrides whose key does not resolve in this data version; they do not apply.
    """

    values: list[dict[str, str]]
    services: list[dict[str, str]]
    override_set: int
    version: str
    sha256: str
    overridden: set[tuple[str, ...]] = field(default_factory=set)
    unresolved: list[OverrideRow] = field(default_factory=list)


def _has_overrides(db: Session) -> bool:
    """Whether this database has the override tables (a municipal installation, migration 0018)."""
    return db.scalar(text("SELECT to_regclass('parameter_override_sets') IS NOT NULL")) is True


def package_rows(db: Session, dv: DataVersion) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """The package's parameter rows as text, in file order."""
    out: dict[str, list[dict[str, str]]] = {"parameter_values": [], "parameter_services": []}
    for table, props in db.execute(
        text(
            "SELECT table_name, properties FROM data_records WHERE data_version_id = :dv "
            "AND table_name IN ('parameter_values', 'parameter_services') ORDER BY row_no"
        ),
        {"dv": dv.id},
    ):
        columns = VALUE_COLUMNS if table == "parameter_values" else SERVICE_COLUMNS
        out[table].append(_row(columns, props))
    return out["parameter_values"], out["parameter_services"]


def latest_set(db: Session, package_id: str) -> int:
    """The newest override set ``N`` of a package id (``0`` when there is none)."""
    if not _has_overrides(db):
        return 0
    return int(
        db.scalar(
            select(func.coalesce(func.max(ParameterOverrideSet.version), 0)).where(
                ParameterOverrideSet.package_id == package_id
            )
        )
        or 0
    )


def override_rows(db: Session, package_id: str, version: int) -> list[OverrideRow]:
    """The rows of override set ``version`` (none for ``0``)."""
    if version == 0 or not _has_overrides(db):
        return []
    found = db.scalar(
        select(ParameterOverrideSet).where(
            ParameterOverrideSet.package_id == package_id,
            ParameterOverrideSet.version == version,
        )
    )
    if found is None:
        raise KeyError(f"override set {version} of {package_id} not found")
    rows = db.scalars(
        select(ParameterOverrideRow)
        .where(ParameterOverrideRow.set_id == found.id)
        .order_by(ParameterOverrideRow.row_no)
    )
    return [
        OverrideRow(
            r.kind,  # type: ignore[arg-type]
            _row(VALUE_COLUMNS if r.kind == "values" else SERVICE_COLUMNS, r.properties),
            r.replaces_sha256,
            r.from_operation_data,
            r.source,
        )
        for r in rows
    ]


def known_ids(db: Session, dv: DataVersion) -> dict[str, set[str]]:
    """Ids a key column may name in this data version (as the package check, ADR 0021)."""
    groups = {
        as_text(p.get("group_id"))
        for (p,) in db.execute(
            text(
                "SELECT properties FROM data_records WHERE data_version_id = :dv AND "
                "table_name = 'groups'"
            ),
            {"dv": dv.id},
        )
    }
    services = {
        as_text(p.get("service_id"))
        for (p,) in db.execute(
            text(
                "SELECT properties FROM data_records WHERE data_version_id = :dv AND "
                "table_name = 'services'"
            ),
            {"dv": dv.id},
        )
    }
    areas: set[str] = set()
    facilities: set[str] = set()
    for layer, props in db.execute(
        text(
            "SELECT layer, properties FROM data_features WHERE data_version_id = :dv AND "
            "layer IN ('spatial_units', 'facilities')"
        ),
        {"dv": dv.id},
    ):
        if layer == "spatial_units":
            areas |= {as_text(props.get("unit_id")), as_text(props.get("municipality_id"))}
        else:
            facilities.add(as_text(props.get("facility_id")))
    return {
        "group_id": {ALL, *groups},
        "service_id": services,
        "mode": set(MODES),
        "component": set(COMPONENTS),
        "area_id": areas - {""},
        "facility_id": facilities,
        "zone_type": set(ZONE_TYPES),
    }


def resolves(override: OverrideRow, known: Mapping[str, set[str]]) -> bool:
    """Whether every id an override names exists in the data version (its key resolves)."""
    row = override.row
    if override.kind == "services":
        return row["service_id"] in known["service_id"]
    if row["parameter"] not in PARAMETERS:
        return False
    return all(not row[c] or row[c] in known[c] for c in KEY_COLUMNS)


def _merge(
    values: list[dict[str, str]],
    services: list[dict[str, str]],
    overrides: Sequence[OverrideRow],
    known: Mapping[str, set[str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], set[tuple[str, ...]], list[OverrideRow]]:
    """Package rows with the overrides applied; overrides that do not resolve are left out."""
    out = {"values": {key_of("values", r): r for r in values}}
    out["services"] = {key_of("services", r): r for r in services}
    overridden: set[tuple[str, ...]] = set()
    unresolved: list[OverrideRow] = []
    for o in overrides:
        if not resolves(o, known):
            unresolved.append(o)
            continue
        key = key_of(o.kind, o.row)
        out[o.kind][key] = o.row
        overridden.add(key)
    return list(out["values"].values()), list(out["services"].values()), overridden, unresolved


def effective_set(db: Session, dv: DataVersion, version: int | None = None) -> Effective:
    """The effective parameter set of ``dv`` with override set ``version`` (newest if ``None``).

    Spec: ADR 0021 "Local overrides in an installation"; Spec 01 R24, R32.
    """
    n = latest_set(db, dv.package_id) if version is None else version
    values, services = package_rows(db, dv)
    merged_values, merged_services, overridden, unresolved = _merge(
        values, services, override_rows(db, dv.package_id, n), known_ids(db, dv)
    )
    return Effective(
        values=merged_values,
        services=merged_services,
        override_set=n,
        version=f"{dv.package_id} {dv.version}+local.{n}",
        sha256=parameter_set_sha256(merged_values, merged_services),
        overridden=overridden,
        unresolved=unresolved,
    )


def _with_unit(row: dict[str, str]) -> dict[str, str]:
    """Fill the unit of a values row from the schema when it is left empty (ADR 0021)."""
    if row.get("unit") or row.get("parameter") not in PARAMETERS:
        return row
    unit = (
        _PRODUCTIVITY_UNIT.get(row.get("component", ""), "")
        if row["parameter"] == "productivity"
        else PARAMETERS[row["parameter"]].unit
    )
    return {**row, "unit": unit}


def normalise(kind: Kind, row: Mapping[str, Any]) -> dict[str, str]:
    """An override row as text in the columns of its file, with its unit filled in."""
    columns = VALUE_COLUMNS if kind == "values" else SERVICE_COLUMNS
    text_row = _row(columns, row)
    return _with_unit(text_row) if kind == "values" else text_row


def _kept_unresolved(
    db: Session, dv: DataVersion, known: Mapping[str, set[str]]
) -> dict[tuple[str, ...], OverrideRow]:
    """The rows of the newest set whose key does not resolve in ``dv``, by key (ADR 0021)."""
    rows = override_rows(db, dv.package_id, latest_set(db, dv.package_id))
    return {key_of(o.kind, o.row): o for o in rows if not resolves(o, known)}


def validate_overrides(db: Session, dv: DataVersion, overrides: Sequence[OverrideRow]) -> list[str]:
    """Problems of an override set against ``dv``, each naming the row ("override row 2: …").

    The effective set they make is checked as a package's parameter set is (ADR 0021 schema).
    An override's source is free text naming the local source, so it need not be a manifest
    source, but it is required. A key that names an unknown id is a problem too, unless the
    newest set already holds the same row: the data changed after it was saved, and it is kept
    without applying, so that it never blocks another change.

    Spec: ADR 0021 "Schema", "Local overrides in an installation".
    """
    known = known_ids(db, dv)
    kept = _kept_unresolved(db, dv, known)
    problems = []
    seen: dict[tuple[str, ...], int] = {}
    for n, o in enumerate(overrides, start=1):
        key = key_of(o.kind, o.row)
        if key in seen:
            problems.append(f"override row {n}: the same key as override row {seen[key]}")
        seen.setdefault(key, n)
        if not resolves(o, known) and (key not in kept or kept[key].row != o.row):
            problems.append(f"override row {n}: a key column names an id not in data {dv.version}")
    if problems:
        return problems
    values, services = package_rows(db, dv)
    labels: dict[tuple[str, ...], str] = {}
    for i, r in enumerate(values, start=2):
        labels[key_of("values", r)] = f"parameters/values.csv line {i}"
    for i, r in enumerate(services, start=2):
        labels[key_of("services", r)] = f"parameters/services.csv line {i}"
    for n, o in enumerate(overrides, start=1):
        labels[key_of(o.kind, o.row)] = f"override row {n}"
    merged_values, merged_services, _, _ = _merge(values, services, overrides, known)
    manifest_sources = {str(s.get("name", "")) for s in dv.manifest.get("sources", [])}
    try:
        check_parameter_set(
            merged_values,
            merged_services,
            groups=known["group_id"] - {ALL},
            package_services=known["service_id"],
            areas=known["area_id"],
            facilities=known["facility_id"],
            sources=manifest_sources | {o.row.get("source", "") for o in overrides} - {""},
            value_labels=[labels[key_of("values", r)] for r in merged_values],
            service_labels=[labels[key_of("services", r)] for r in merged_services],
        )
    except ParameterSetError as exc:
        return [str(exc)]
    return []


def save_override_set(
    db: Session,
    dv: DataVersion,
    overrides: Sequence[OverrideRow],
    *,
    note: str = "",
    created_by: int | None = None,
) -> int:
    """Save ``overrides`` as the next immutable set of ``dv``'s package id (caller commits).

    Each row records the hash of the package row it replaces now (``None`` when it adds a key).
    A kept row whose key does not resolve keeps the hash it had.

    Returns:
        The new set's version ``N``.

    Raises:
        ParameterSetError: With every problem of :func:`validate_overrides`, one per line.
    """
    if problems := validate_overrides(db, dv, overrides):
        raise ParameterSetError("\n".join(problems))
    values, services = package_rows(db, dv)
    current = {key_of("values", r): row_sha256("values", r) for r in values}
    current |= {key_of("services", r): row_sha256("services", r) for r in services}
    kept = _kept_unresolved(db, dv, known_ids(db, dv))
    replaced = current | {key: o.replaces_sha256 for key, o in kept.items()}
    version = latest_set(db, dv.package_id) + 1
    saved = ParameterOverrideSet(
        package_id=dv.package_id, version=version, note=note, created_by=created_by
    )
    db.add(saved)
    db.flush()
    for n, o in enumerate(overrides, start=1):
        db.add(
            ParameterOverrideRow(
                set_id=saved.id,
                row_no=n,
                kind=o.kind,
                properties=o.row,
                replaces_sha256=replaced.get(key_of(o.kind, o.row)),
                from_operation_data=o.from_operation_data,
                source=o.source,
            )
        )
    return version


@dataclass(frozen=True)
class Reconciled:
    """An override whose package row changed, disappeared or appeared, or whose key is gone.

    Attributes:
        row_no: Its row in the override set (from 1).
        override: The override.
        status: ``changed`` (the package row it replaced differs now, or the package now has a
            row with a key the override added), ``matches`` (likewise, and the package's row now
            draws what the override does: it is the default, ADR 0014 A10), ``removed`` (the
            package row it replaced is gone), ``unresolved`` (its key names an id the data
            version does not have: it does not apply).
        package_row: The package row with its key now, if any.
    """

    row_no: int
    override: OverrideRow
    status: Literal["changed", "matches", "removed", "unresolved"]
    package_row: dict[str, str] | None


def reconcile(db: Session, dv: DataVersion) -> list[Reconciled]:
    """Overrides of the newest set to keep or drop after a package change (ADR 0021).

    Spec: ADR 0021 "Local overrides in an installation" (new package version).
    """
    n = latest_set(db, dv.package_id)
    overrides = override_rows(db, dv.package_id, n)
    if not overrides:
        return []
    known = known_ids(db, dv)
    values, services = package_rows(db, dv)
    package = {key_of("values", r): r for r in values} | {
        key_of("services", r): r for r in services
    }
    out = []
    for i, o in enumerate(overrides, start=1):
        now = package.get(key_of(o.kind, o.row))
        if not resolves(o, known):
            out.append(Reconciled(i, o, "unresolved", now))
        elif now is None:
            if o.replaces_sha256 is not None:
                out.append(Reconciled(i, o, "removed", None))
        elif (current := row_sha256(o.kind, now)) != o.replaces_sha256:
            same = current == row_sha256(o.kind, o.row)
            out.append(Reconciled(i, o, "matches" if same else "changed", now))
    return out
