"""Checks of the parameter set layer of a data package (ADR 0021, schema 2.1).

The layer is two CSV files: ``parameters/values.csv`` (one uncertain parameter of the Paper 1
model per row, with its distribution, source and source-ladder level) and
``parameters/services.csv`` (the service configuration). This module checks the rules of the
ADR 0021 schema: known parameter codes and units, the key columns each parameter needs or must
leave empty, the columns of each distribution family and their ranges, sources named in the
manifest, source-ladder levels, unique keys, one configuration row per service with a visit
length, a staff ``T₀`` for every mode of a staff-travel service, and a productivity row for
every capacity component a service uses.

It does **not** resolve cells (which row applies to a unit, group, service and mode) or draw
values: that is the job of ``solidaritynode_core.accessibility.resolve_t0`` and the sampler
(#70, #72). A cell with no matching row is reported there.
Values are never interpreted; widths of the ladder levels and dependences are OQ-45.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass
from typing import Any

from solidaritynode_backend.messages import msg

ALL = "ALL"
"""The all-residents lens in ``group_id``; never a package group id (ADR 0021)."""

KEY_COLUMNS = (
    "group_id",
    "service_id",
    "mode",
    "component",
    "area_id",
    "facility_id",
    "zone_type",
)
"""Key columns of a row. ``zone_type`` (urban, peri_urban, rural; #208, OQ-53) is optional in
the file: a package made before it has no such column, read as empty."""
FAMILY_COLUMNS: dict[str, tuple[str, ...]] = {
    "pert": ("low", "most_likely", "high"),
    "triangular": ("low", "most_likely", "high"),
    "beta": ("alpha", "beta"),
    "lognormal": ("median", "gsd"),
    "fixed": ("value",),
}
NUMBER_COLUMNS = ("low", "most_likely", "high", "alpha", "beta", "median", "gsd", "value")
VALUE_COLUMNS = (
    "parameter",
    *KEY_COLUMNS,
    "family",
    *NUMBER_COLUMNS,
    "unit",
    "source",
    "source_level",
    "note",
)
SERVICE_COLUMNS = (
    "service_id",
    "who_travels",
    "visit_length_min",
    "uses_places",
    "uses_staff_hours",
    "uses_opening_hours",
)
MODES = frozenset({"walk", "car", "public_transport"})
"""Modes of ``t0`` and ``t0_staff`` rows; ``public_transport`` is the round trip by timetable
(OQ-52; schema 2.1, #64), used where the package has timetables."""
STAFF_MODES = ("walk", "car")
"""Modes every staff-travel service needs a ``t0_staff`` row for (R12, OQ-52); a
``public_transport`` row is optional, for packages with timetables (#64)."""
COMPONENTS = ("places", "staff_hours", "opening_hours")
ZONE_TYPES = ("urban", "peri_urban", "rural")
"""Zone types for traffic and parking (OQ-53, OQ-54; the ``zones`` layer of a package, #208)."""
_PLAIN_NUMBER = re.compile(r"-?\d+(\.\d+)?([eE][-+]?\d+)?")
_THREE_POINT = frozenset({"pert", "triangular", "fixed"})


@dataclass(frozen=True)
class _Parameter:
    required: tuple[str, ...]
    optional: tuple[str, ...]
    unit: str
    families: frozenset[str]
    ladder: frozenset[str]
    share: bool = False


PARAMETERS: dict[str, _Parameter] = {
    "demand_rate": _Parameter(
        ("group_id", "service_id"),
        ("area_id",),
        "share per week",
        frozenset({"beta", "pert", "triangular", "fixed"}),
        frozenset(),
        share=True,
    ),
    "intensity": _Parameter(
        ("group_id", "service_id"),
        (),
        "service units per person per week",
        frozenset({"lognormal", "pert", "triangular", "fixed"}),
        frozenset(),
    ),
    "t0": _Parameter(
        ("mode",),
        ("group_id", "service_id"),
        "minutes",
        frozenset({"lognormal", "pert", "triangular", "fixed"}),
        frozenset(),
    ),
    "t0_staff": _Parameter(
        ("service_id", "mode"),
        (),
        "minutes",
        frozenset({"lognormal", "pert", "triangular", "fixed"}),
        frozenset(),
    ),
    "car_access_share": _Parameter(
        ("group_id",),
        ("area_id",),
        "share",
        frozenset({"beta", "pert", "triangular", "fixed"}),
        frozenset({"area", "national"}),
        share=True,
    ),
    "productivity": _Parameter(
        ("service_id", "component"),
        (),
        "",  # depends on the component: see _productivity_unit
        frozenset({"lognormal", "pert", "triangular", "fixed"}),
        frozenset({"regulatory", "expert"}),
    ),
    "availability": _Parameter(
        (),
        ("facility_id", "service_id"),
        "share",
        frozenset({"beta", "pert", "triangular", "fixed"}),
        frozenset({"facility_data", "expert"}),
        share=True,
    ),
    "mean_duration": _Parameter(
        ("group_id", "service_id"),
        (),
        "weeks",
        frozenset({"lognormal", "pert", "triangular", "fixed"}),
        frozenset(),
    ),
    # Traffic on car times and parking per car trip, by zone type; without a zone type the row
    # applies to the whole study area (OQ-53; #208). The model applies them from #204.
    "traffic_factor": _Parameter(
        (),
        ("zone_type",),
        "factor",
        frozenset({"lognormal", "pert", "triangular", "fixed"}),
        frozenset(),
    ),
    "parking_min": _Parameter(
        (),
        ("zone_type",),
        "minutes per car trip",
        frozenset({"lognormal", "pert", "triangular", "fixed"}),
        frozenset(),
    ),
    # OQ-45 (amended 2026-12-16): the factor that widens expert ranges at the draw (default
    # 2.4, McKenzie 2008) and the width of a facility input given by an expert (±50 %).
    "expert_widening": _Parameter((), (), "factor", frozenset({"fixed"}), frozenset()),
    "width_expert": _Parameter((), (), "share", frozenset({"fixed"}), frozenset(), share=True),
}
_PRODUCTIVITY_UNIT = {
    "places": "service units per place",
    "staff_hours": "service units per staff hour",
    "opening_hours": "service units per opening hour",
}


class ParameterSetError(ValueError):
    """The parameter set breaks a rule of ADR 0021 (the message names the row and the rule)."""


@dataclass(frozen=True)
class ParameterSetSummary:
    """What a valid parameter set holds, for the import preview."""

    values: int
    services: int
    per_parameter: dict[str, int]
    placeholders: int


def _plain_number(text: str) -> float | None:
    """The finite number a text says in digits (as the package check), ``None`` for any other."""
    number = float(text) if _PLAIN_NUMBER.fullmatch(text.strip()) else math.inf
    return number if math.isfinite(number) else None


def _number(row: Mapping[str, str], column: str) -> float:
    return float(row[column])


def check_numbers(where: str, row: Mapping[str, str]) -> None:
    """Check that every number a row gives can be read: ``NaN``, ``1,200`` or ``1e999`` cannot.

    Args:
        where: How the message names the row.
        row: A row of ``values.csv`` as text; empty columns are skipped.

    Raises:
        ParameterSetError: On the first value that is not a finite number.
    """
    for column in NUMBER_COLUMNS:
        value = (row.get(column) or "").strip()
        if value and _plain_number(value) is None:
            raise ParameterSetError(msg("params.not_a_number", where=where, value=value))


def _check_family(where: str, row: Mapping[str, str], spec: _Parameter) -> None:
    family = row["family"]
    if family not in FAMILY_COLUMNS:
        raise ParameterSetError(
            f"{where}: unknown family {family!r} (expected one of {', '.join(FAMILY_COLUMNS)})"
        )
    if family not in spec.families:
        raise ParameterSetError(
            f"{where}: family {family} is not allowed for {row['parameter']} "
            f"(allowed: {', '.join(sorted(spec.families))})"
        )
    needed = FAMILY_COLUMNS[family]
    if missing := [c for c in needed if not row[c].strip()]:
        raise ParameterSetError(f"{where}: family {family} needs {', '.join(missing)}")
    if extra := [c for c in NUMBER_COLUMNS if c not in needed and row[c].strip()]:
        raise ParameterSetError(
            f"{where}: family {family} uses only {', '.join(needed)}; leave {', '.join(extra)} "
            "empty"
        )
    check_numbers(where, row)
    if family in ("pert", "triangular"):
        low, mode, high = (_number(row, c) for c in needed)
        if not (low <= mode <= high and low < high):
            raise ParameterSetError(f"{where}: needs low <= most_likely <= high and low < high")
    elif family == "beta":
        if _number(row, "alpha") <= 0 or _number(row, "beta") <= 0:
            raise ParameterSetError(f"{where}: alpha and beta must be > 0")
    elif family == "lognormal" and (_number(row, "median") <= 0 or _number(row, "gsd") <= 1):
        raise ParameterSetError(f"{where}: needs median > 0 and gsd > 1")
    if spec.share and family in _THREE_POINT and any(not 0 <= _number(row, c) <= 1 for c in needed):
        raise ParameterSetError(f"{where}: {row['parameter']} is a share, values in [0, 1]")


def _check_visit_length(where: str, text: str) -> None:
    """Check the visit length of a service: minutes, greater than 0 and at most a day (R12)."""
    minutes = _plain_number(text)
    if minutes is None or not 0 < minutes <= 24 * 60:
        raise ParameterSetError(msg("params.visit_length", where=where))


def check_parameter_set(
    values: Sequence[Mapping[str, str]],
    services: Sequence[Mapping[str, str]],
    *,
    groups: Set[str],
    package_services: Set[str],
    areas: Set[str],
    facilities: Set[str],
    sources: Set[str],
    value_labels: Sequence[str] | None = None,
    service_labels: Sequence[str] | None = None,
) -> ParameterSetSummary:
    """Check the parameter set layer of a package against the ADR 0021 schema.

    Args:
        values: Rows of ``parameters/values.csv`` (column name to text).
        services: Rows of ``parameters/services.csv``.
        groups: Group ids of the package (``ALL`` must not be one of them).
        package_services: Service ids of the package.
        areas: Municipality and spatial unit ids of the package (for ``area_id``).
        facilities: Facility ids of the package.
        sources: ``sources[].name`` of the manifest (and, for an effective set with local
            overrides, the free-text sources of the override rows; ADR 0021).
        value_labels: How messages name each row of ``values`` (default: its line in
            ``parameters/values.csv``); for local overrides, for example "override row 2".
        service_labels: The same for ``services``.

    Returns:
        Counts for the import preview (rows, rows per parameter, rows noted as placeholders).

    Raises:
        ParameterSetError: On the first broken rule, naming the line and the rule.

    Spec: ADR 0021 "Schema" (Spec 01 §4.2, R9, R12, R15, R16; OQ-52).
    """
    if ALL in groups:
        raise ParameterSetError(f"tables/groups.csv: {ALL} is reserved for all residents")
    known = {
        "group_id": {ALL, *groups},
        "service_id": set(package_services),
        "mode": set(MODES),
        "component": set(COMPONENTS),
        "area_id": set(areas),
        "facility_id": set(facilities),
        "zone_type": set(ZONE_TYPES),
    }
    keys: Counter[tuple[str, ...]] = Counter()
    productivity: set[tuple[str, str]] = set()
    staff_t0: set[tuple[str, str]] = set()
    for n, row in enumerate(values, start=2):
        where = value_labels[n - 2] if value_labels else f"parameters/values.csv line {n}"
        parameter = row["parameter"]
        spec = PARAMETERS.get(parameter)
        if spec is None:
            raise ParameterSetError(
                f"{where}: unknown parameter {parameter!r} "
                f"(expected one of {', '.join(PARAMETERS)})"
            )
        for column in KEY_COLUMNS:
            value = (row.get(column) or "").strip()
            if column in spec.required and not value:
                raise ParameterSetError(f"{where}: {parameter} needs {column}")
            if value and column not in (*spec.required, *spec.optional):
                raise ParameterSetError(f"{where}: {parameter} takes no {column}; leave it empty")
            if value and value not in known[column]:
                raise ParameterSetError(f"{where}: unknown {column} {value!r}")
        _check_family(where, row, spec)
        unit = _PRODUCTIVITY_UNIT[row["component"]] if parameter == "productivity" else spec.unit
        if row["unit"] != unit:
            raise ParameterSetError(
                f"{where}: unit of {parameter} is {unit!r}, not {row['unit']!r}"
            )
        if not row["source"].strip():
            raise ParameterSetError(f"{where}: source is required")
        if row["source"] not in sources:
            raise ParameterSetError(
                f"{where}: source {row['source']!r} is not a name in the manifest's sources"
            )
        level = row["source_level"].strip()
        if level and level not in spec.ladder:
            allowed = ", ".join(sorted(spec.ladder)) or "none yet; leave it empty"
            raise ParameterSetError(
                f"{where}: source_level {level!r} is not a level of {parameter} ({allowed})"
            )
        key = (parameter, *((row.get(c) or "").strip() for c in KEY_COLUMNS))
        keys[key] += 1
        if keys[key] > 1:
            raise ParameterSetError(f"{where}: a row with the same key is already in the file")
        if parameter == "productivity":
            productivity.add((row["service_id"], row["component"]))
        if parameter == "t0_staff":
            staff_t0.add((row["service_id"], row["mode"]))

    seen: set[str] = set()
    for n, row in enumerate(services, start=2):
        where = service_labels[n - 2] if service_labels else f"parameters/services.csv line {n}"
        sid = row["service_id"]
        if sid not in package_services:
            raise ParameterSetError(f"{where}: unknown service_id {sid!r}")
        if sid in seen:
            raise ParameterSetError(f"{where}: service {sid} is configured twice")
        seen.add(sid)
        who = row["who_travels"]
        if who not in ("residents", "staff"):
            raise ParameterSetError(f"{where}: who_travels must be residents or staff")
        _check_visit_length(where, row["visit_length_min"])
        if who == "staff" and (missing := [m for m in STAFF_MODES if (sid, m) not in staff_t0]):
            raise ParameterSetError(
                msg("params.no_staff_t0", where=where, service=sid, modes=", ".join(missing))
            )
        if who == "residents" and any(s == sid for s, _ in staff_t0):
            raise ParameterSetError(msg("params.unused_staff_t0", where=where, service=sid))
        used = []
        for component in COMPONENTS:
            flag = row[f"uses_{component}"]
            if flag not in ("true", "false"):
                raise ParameterSetError(f"{where}: uses_{component} must be true or false")
            if flag == "true":
                used.append(component)
                if (sid, component) not in productivity:
                    raise ParameterSetError(
                        msg(
                            "params.no_productivity",
                            where=where,
                            service=sid,
                            component=component,
                        )
                    )
        if not used:
            raise ParameterSetError(msg("params.no_component", where=where, service=sid))
    if missing := sorted(set(package_services) - seen):
        raise ParameterSetError(f"parameters/services.csv: no row for {', '.join(missing)}")

    per_parameter = Counter(row["parameter"] for row in values)
    return ParameterSetSummary(
        values=len(values),
        services=len(services),
        per_parameter={p: per_parameter[p] for p in PARAMETERS if per_parameter[p]},
        placeholders=sum("placeholder" in row["note"].lower() for row in values),
    )


def summary_dict(summary: ParameterSetSummary | None) -> dict[str, Any] | None:
    """Return the preview form of a summary (``None`` when the package has no parameter set)."""
    if summary is None:
        return None
    return {
        "values": summary.values,
        "services": summary.services,
        "per_parameter": summary.per_parameter,
        "placeholders": summary.placeholders,
    }


def parameter_set_sha256(
    values: Sequence[Mapping[str, Any]], services: Sequence[Mapping[str, Any]]
) -> str:
    """SHA-256 of the effective parameter set (ADR 0021, "Local overrides").

    The canonical JSON of the rows sorted by key covers the key, the family, the distribution
    columns and the service configuration. ``source``, ``source_level``, ``note`` and ``unit``
    are left out: they describe a value without changing what is drawn. The one exception is an
    expert's three-point range, which is widened at the draw (OQ-45): it adds ``expert``, so
    that marking or unmarking it changes the hash; other rows hash as before.
    """
    kept = ("parameter", *KEY_COLUMNS, "family", *NUMBER_COLUMNS)

    def cell(value: object) -> str:
        return "" if value is None else str(value).strip()

    def value_row(r: Mapping[str, Any]) -> dict[str, str]:
        out = {c: cell(r.get(c)) for c in kept}
        # A row without a zone type hashes as before the column existed (#208), so the sets
        # and override rows stored earlier keep their hashes.
        if not out["zone_type"]:
            del out["zone_type"]
        if cell(r.get("source_level")) == "expert" and out["family"] in ("pert", "triangular"):
            out["expert"] = "1"
        return out

    rows = sorted(
        (value_row(r) for r in values),
        key=lambda r: [r.get(c, "") for c in ("parameter", *KEY_COLUMNS)],
    )
    config = sorted(
        ({c: cell(r.get(c)) for c in SERVICE_COLUMNS} for r in services),
        key=lambda r: r["service_id"],
    )
    canonical = json.dumps(
        {"values": rows, "services": config}, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


BUFFER_T0_MODES = ("walk", "car")
"""Modes whose ``T₀`` is compared with the buffer's time limit: the hub builds the buffer with
walking and car times (OQ-28; ``solidaritynode_core.accessibility.BUFFER_MODES``)."""


@dataclass(frozen=True)
class BufferLimitWarning:
    """A ``T₀`` in use may reach beyond the package's buffer (Spec 01 R2; OQ-28 decision 1).

    Attributes:
        limit_min: The buffer's time limit in the manifest (``buffer.time_limit_min``), minutes.
        t0_max_min: The largest ``T₀`` the parameter set can draw for walking or car, minutes;
            ``None`` when a row has no upper bound (lognormal).
    """

    limit_min: float
    t0_max_min: float | None


def _upper(row: Mapping[str, Any]) -> float | None:
    """The largest value a row can draw: ``high`` (PERT, triangular), ``value`` (fixed).

    ``None`` for a lognormal row, which has no upper bound.
    """
    family = row.get("family")
    if family in ("pert", "triangular"):
        return float(row["high"])
    if family == "fixed":
        return float(row["value"])
    return None


def _buffer_t0_uppers(values: Sequence[Mapping[str, Any]]) -> list[float | None]:
    """Upper values of the ``T₀`` rows the buffer must cover: residents and staff, walk and car."""
    return [
        _upper(r)
        for r in values
        if r.get("parameter") in ("t0", "t0_staff") and r.get("mode") in BUFFER_T0_MODES
    ]


def buffer_t0_upper(values: Sequence[Mapping[str, Any]]) -> tuple[float | None, str | None]:
    """The buffer's time limit a parameter set gives: the largest upper value of its ``T₀``.

    Args:
        values: Rows of ``parameters/values.csv``.

    Returns:
        ``(minutes, None)``: the largest value the walking and car rows of ``t0`` (residents)
        and ``t0_staff`` can draw, over every group and service. When one of these rows is
        lognormal the reason is ``no_upper_bound`` and the minutes are the largest of the other
        rows (``None`` without any). ``(None, "no_t0")`` when none has a value above 0.

    Spec: Spec 01 R2; OQ-28 decision 1 and its amendment of 2026-12-25 (#307). Public transport
    does not count: the buffer is selected with walking and car times.
    """
    uppers = _buffer_t0_uppers(values)
    largest = max((u for u in uppers if u is not None), default=0.0)
    if any(u is None for u in uppers):
        return (largest if largest > 0 else None), "no_upper_bound"
    return (largest, None) if largest > 0 else (None, "no_t0")


def buffer_limit_warning(
    manifest: Mapping[str, Any], values: Sequence[Mapping[str, Any]]
) -> BufferLimitWarning | None:
    """Warn when a walking or car ``T₀`` can exceed the buffer's time limit (Spec 01 R2).

    Args:
        manifest: The package manifest; ``buffer.time_limit_min`` is the limit (packages
            without it, built with another buffer rule, never warn).
        values: Rows of ``parameters/values.csv`` in use.

    Returns:
        The warning, or ``None`` when every ``t0`` and ``t0_staff`` row for walking or car has
        an upper bound within the limit.
    """
    limit = (manifest.get("buffer") or {}).get("time_limit_min")
    if limit is None:
        return None
    uppers = _buffer_t0_uppers(values)
    if any(u is None for u in uppers):
        return BufferLimitWarning(float(limit), None)
    largest = max((u for u in uppers if u is not None), default=None)
    if largest is not None and largest > float(limit):
        return BufferLimitWarning(float(limit), largest)
    return None
