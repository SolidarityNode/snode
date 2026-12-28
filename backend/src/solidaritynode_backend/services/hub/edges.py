"""Corrections of network edges through the hub's form (ADR 0024, ADR 0014; DP-003 step 5c; #188).

The hub corrects the **attributes** of an edge: per mode the direction and the minutes in each
open direction, and whether a scenario may close it (``closable``). Its geometry and its ends come
from the network source only. The flow is that of a facility edit (DP-004):

1. **propose** (analysts and administrators): the form becomes a pending changeset of kind
   ``edge`` with a validation report and the field-level differences;
2. **approve** (administrators): the values are written to the curated edge, with a processing
   record, and the connectivity check per mode (ADR 0024) is queued as a background job; or
   **reject** (:func:`~solidaritynode_backend.services.hub.facilities.reject_changeset`).

**Corrections outlive the base step.** The edge keeps, in its internal property ``_corrected``,
the corrected values with those of the source. The two directions of a mode are one correction: they
are kept, compared with the source and given up together, so a corrected direction never mixes with
the source's other one. Every base step puts the corrected values back on the edge it read
(:func:`apply_corrections`), as long as the edge joins the same two nodes in the same drawing order
and some mode can still use it. It warns when it cannot, or when the source's own values changed,
until a new changeset corrects the edge again or confirms the correction (same values).
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from solidaritynode_core.accessibility import directed_graph, reach_problems, strong_components
from solidaritynode_core.model import TransportMode
from solidaritynode_core.model.study_area import NetworkEdge
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from solidaritynode_backend.config import Settings
from solidaritynode_backend.jobs import JobCancelledError, JobContext, JobRunner
from solidaritynode_backend.messages import msg
from solidaritynode_backend.services.hub.common import (
    BASE_NOTE,
    Check,
    HubError,
    add_record,
    check,
    finish_record,
    jsonb,
)
from solidaritynode_backend.services.hub.direction import MODES
from solidaritynode_backend.services.hub.facilities import changeset_detail, changeset_row
from solidaritynode_backend.services.hub.origins import with_origins
from solidaritynode_backend.services.hub.sources import latest_sources

__all__ = [
    "CHECK_JOB_KIND",
    "FIELDS",
    "ModeEdit",
    "apply_corrections",
    "approve_edge_changeset",
    "connectivity_checks",
    "edge_changeset",
    "edge_history",
    "list_edges",
    "lock_corrections",
    "network_edge",
    "run_network_check",
]

CHECK_JOB_KIND = "hub_network_check"
Direction = Literal["both", "forward", "backward", "none"]
"""How a mode uses an edge: both ways, only as drawn (from → to), only against the drawing
(to → from), or not at all. The names are those of a network source (DP-003 step 5a)."""

FIELDS = (
    "travel_time_walk_min",
    "travel_time_walk_tf_min",
    "travel_time_car_min",
    "travel_time_car_tf_min",
    "closable",
)
"""What a correction may change; everything else on an edge comes from the source."""
_ENDS = ("from_node_id", "to_node_id")
_GROUPS = {
    **{mode: (f"travel_time_{mode}_min", f"travel_time_{mode}_tf_min") for mode in MODES},
    "closable": ("closable",),
}
"""Values that are one correction: both directions of a mode together; ``closable`` by itself."""
_COLUMNS = {
    "travel_time_walk_min": "walk",
    "travel_time_walk_tf_min": "walk_tf",
    "travel_time_car_min": "car",
    "travel_time_car_tf_min": "car_tf",
    "closable": "closable",
}
"""Field → column of the base step's temporary table ``hb_edge``."""
_LOCK = 188_024
"""Advisory lock: base steps share it while they rewrite edges; an approval needs it alone."""


@dataclass(frozen=True)
class ModeEdit:
    """What the form says about one mode: its direction and the minutes of each open direction."""

    direction: Direction
    from_to_min: float | None = None
    to_from_min: float | None = None


def _columns(mode: str) -> tuple[str, str]:
    return f"travel_time_{mode}_min", f"travel_time_{mode}_tf_min"


def _state(props: Mapping[str, Any]) -> dict[str, Any]:
    """The correctable values of an edge, with its ends (the changeset's ``before``)."""
    out: dict[str, Any] = {end: props.get(end) for end in _ENDS}
    for mode in MODES:
        there, back = _columns(mode)
        out[there] = props.get(there)
        out[back] = props.get(back, props.get(there))  # onboarded before ADR 0024: both ways alike
    out["closable"] = bool(props.get("closable"))
    return out


def _seen(props: Mapping[str, Any]) -> dict[str, Any]:
    """The state a changeset is prepared on: the values, and the correction with its source."""
    return {**_state(props), "_corrected": props.get("_corrected")}


def _corrected_fields(props: Mapping[str, Any]) -> list[str]:
    """The fields whose value differs from the source's because of a correction."""
    corrected = props.get("_corrected") or {"values": {}, "source": {}}
    return sorted(f for f, v in corrected["values"].items() if v != corrected["source"][f])


def lock_corrections(db: Session, *, exclusive: bool) -> bool:
    """Keep base steps and approved corrections apart until the transaction ends.

    A base step waits for an approval in progress (short). An approval does not wait for a base
    step (long): it returns ``False``.
    """
    if exclusive:
        got = db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK}).scalar_one()
        return bool(got)
    db.execute(text("SELECT pg_advisory_xact_lock_shared(:k)"), {"k": _LOCK})
    return True


# --- Reading -------------------------------------------------------------------------------


def list_edges(db: Session, municipality_id: str) -> list[dict[str, Any]]:
    """Return the open edges of a municipality, with their geometry in WGS 84.

    An edge belongs to the municipality of its ``from`` node (DP-003).
    """
    rows = db.execute(
        text(
            "SELECT feature_id, municipality_id, properties, quality, "
            "ST_AsGeoJSON(ST_Transform(geom, 4326), 6) AS geometry FROM hub_features "
            "WHERE layer = 'network_edges' AND valid_to IS NULL "
            "AND municipality_id = :m ORDER BY feature_id"
        ),
        {"m": municipality_id},
    ).mappings()
    return [
        {
            "edge_id": r["feature_id"],
            "municipality_id": r["municipality_id"],
            "quality": r["quality"],
            **_state(r["properties"]),
            "length_m": r["properties"].get("length_m"),
            "steps": bool(r["properties"].get("steps")),
            "corrected_fields": _corrected_fields(r["properties"]),
            "geometry": json.loads(r["geometry"]),
        }
        for r in rows
    ]


def edge_history(db: Session, edge_id: str) -> list[dict[str, Any]]:
    """Return every approved correction of an edge, oldest first, with author, date and approver.

    Raises:
        HubError: If the edge does not exist.
    """
    exists = db.execute(
        text("SELECT 1 FROM hub_features WHERE layer = 'network_edges' AND feature_id = :e"),
        {"e": edge_id},
    ).first()
    if not exists:
        raise HubError("hub.edge.not_found", status=404, id=edge_id)
    return [
        dict(r)
        for r in db.execute(
            text(
                "SELECT c.id AS changeset_id, c.kind, i.action, i.fields, i.before, i.after, "
                "c.source, c.comment, c.file_name, c.created_at, u.name AS created_by_name, "
                "c.decided_at, d.name AS decided_by_name, c.decision_comment "
                "FROM hub_changeset_items i JOIN hub_changesets c ON c.id = i.changeset_id "
                "LEFT JOIN users u ON u.id = c.created_by LEFT JOIN users d ON d.id = c.decided_by "
                "WHERE i.edge_id = :e AND c.status = 'approved' ORDER BY c.decided_at, c.id"
            ),
            {"e": edge_id},
        ).mappings()
    ]


# --- Proposing -----------------------------------------------------------------------------


def _mode_values(
    edge_id: str, mode: str, edit: ModeEdit, report: list[Check]
) -> tuple[float | None, float | None]:
    """The two times the form gives for a mode; an open direction needs minutes above 0."""
    there, back = edit.from_to_min, edit.to_from_min
    for open_, value, code in (
        (edit.direction in ("both", "forward"), there, "from_to"),
        (edit.direction in ("both", "backward"), back, "to_from"),
    ):
        if open_ and (value is None or not math.isfinite(value) or value <= 0):
            report.append(check(f"hub.edge.minutes_{code}", "error", id=edge_id, mode=mode))
        elif not open_ and value is not None:
            report.append(check("hub.edge.minutes_closed", "error", id=edge_id, mode=mode))
    return there, back


def edge_changeset(
    db: Session,
    edge_id: str,
    modes: Mapping[str, ModeEdit],
    closable: bool | None,
    comment: str,
    user_id: int,
) -> int:
    """Create a pending changeset with a correction of one edge; return its id.

    The same values again are accepted only while the base step warns that the source changed a
    corrected value: approving them confirms the correction.

    Args:
        db: Session (the caller commits).
        edge_id: The edge; it must be open.
        modes: Per mode (``walk``, ``car``), direction and minutes; a mode left out keeps its
            values.
        closable: Whether a scenario may close the edge; ``None`` keeps the value.
        comment: Why, for the history.
        user_id: Author.

    Raises:
        HubError: If there is no such edge, it is closed, or the form changes nothing.
    """
    row = db.execute(
        text(
            "SELECT municipality_id, properties, valid_to FROM hub_features "
            "WHERE layer = 'network_edges' AND feature_id = :e"
        ),
        {"e": edge_id},
    ).one_or_none()
    if row is None:
        raise HubError("hub.edge.not_found", status=404, id=edge_id)
    if row.valid_to is not None:
        raise HubError("hub.edge.closed", status=409, id=edge_id)
    before = _state(row.properties)
    after = dict(before)
    report: list[Check] = []
    for mode in MODES:
        edit = modes.get(mode)
        if edit is None:
            continue
        there, back = _columns(mode)
        if (edit.from_to_min, edit.to_from_min) == (before[there], before[back]) and (
            _direction(before, mode) == edit.direction
        ):
            continue  # unchanged: not judged again (a source may have a time of 0)
        after[there], after[back] = _mode_values(edge_id, mode, edit, report)
    if closable is not None:
        after["closable"] = closable
    if all(_direction(after, mode) == "none" for mode in MODES):
        report.append(check("hub.edge.no_mode", "error", id=edge_id))
    fields = [f for f in FIELDS if before[f] != after[f]]
    if not fields and not report:
        if not (row.properties.get("_corrected") or {}).get("source_changed"):
            raise HubError("hub.edge.no_changes", id=edge_id)
        report.append(check("hub.edge.confirms", "info", id=edge_id))
    errors = sum(1 for c in report if c["severity"] == "error")
    network = latest_sources(db).get("network")
    # JSON has no NaN or infinity; such a value is an error of the report already.
    shown = {
        k: None if isinstance(v, float) and not math.isfinite(v) else v for k, v in after.items()
    }
    changeset_id = int(
        db.execute(
            text(
                "INSERT INTO hub_changesets (kind, municipality_id, source, comment, licence, "
                "attribution, is_correction, report, created_by) VALUES ('edge', :m, "
                "'manual edit', :c, :l, 'Manual edit in the hub', true, CAST(:r AS jsonb), :u) "
                "RETURNING id"
            ),
            {
                "m": row.municipality_id,
                "c": comment,
                # A corrected network stays under the licence of its source.
                "l": str(network["licence"]) if network else "unknown",
                "r": jsonb(
                    {
                        "entries": report,
                        "errors": errors,
                        "warnings": 0,
                        "summary": {"add": 0, "update": 1, "close": 0},
                    }
                ),
                "u": user_id,
            },
        ).scalar_one()
    )
    db.execute(
        text(
            "INSERT INTO hub_changeset_items (changeset_id, item_no, action, edge_id, label, "
            "before, after, fields) VALUES (:c, 1, 'update', :e, :l, CAST(:b AS jsonb), "
            "CAST(:a AS jsonb), :f)"
        ),
        {
            "c": changeset_id,
            "e": edge_id,
            "l": f"{before['from_node_id']} → {before['to_node_id']}",
            "b": jsonb(_seen(row.properties)),
            "a": jsonb(shown),
            "f": fields,
        },
    )
    return changeset_id


def _direction(state: Mapping[str, Any], mode: str) -> Direction:
    there, back = (state[c] is not None for c in _columns(mode))
    if there and back:
        return "both"
    return "forward" if there else "backward" if back else "none"


# --- Deciding ------------------------------------------------------------------------------


def approve_edge_changeset(
    db: Session, runner: JobRunner, changeset_id: int, user_id: int, comment: str = ""
) -> dict[str, int]:
    """Write a pending correction to its edge and queue the connectivity check (administrators).

    Returns:
        ``record_id`` (the correction) and ``check_record_id`` (the connectivity check).

    Raises:
        HubError: If the changeset is not pending, its report has errors, the edge changed since
            the preview, or a base step is rewriting the network now (try again when it ends).
    """
    cs = changeset_row(db, changeset_id, lock=True)
    if cs["status"] != "pending":
        raise HubError(
            "hub.error.changeset_decided", status=409, id=changeset_id, state=cs["status"]
        )
    if int(cs["report"].get("errors", 0)):
        raise HubError("hub.edge.has_errors", status=409, id=changeset_id)
    if not lock_corrections(db, exclusive=True):
        raise HubError("hub.edge.base_running", status=409)
    item = changeset_detail(db, changeset_id)["items"][0]
    edge_id, municipality = str(item["edge_id"]), str(cs["municipality_id"])
    row = db.execute(
        text(
            "SELECT properties, valid_to FROM hub_features "
            "WHERE layer = 'network_edges' AND feature_id = :e FOR UPDATE"
        ),
        {"e": edge_id},
    ).one_or_none()
    if row is None or row.valid_to is not None or _seen(row.properties) != item["before"]:
        raise HubError("hub.edge.stale", status=409, id=edge_id)
    before, after = item["before"], item["after"]
    earlier = (row.properties.get("_corrected") or {}).get("source", {})
    values: dict[str, Any] = {}
    source: dict[str, Any] = {}
    for names in _GROUPS.values():
        given = {f: earlier.get(f, before[f]) for f in names}
        wanted = {f: after[f] for f in names}
        if wanted != given:  # otherwise it is what the source says: nothing to keep
            values |= wanted
            source |= given
    props = {**row.properties, **{f: after[f] for f in FIELDS}}
    props.pop("_corrected", None)
    if values:
        props["_corrected"] = {"values": values, "source": source}
    db.execute(
        text(
            "UPDATE hub_features SET properties = CAST(:p AS jsonb), updated_at = now() "
            "WHERE layer = 'network_edges' AND feature_id = :e"
        ),
        {"p": jsonb(props), "e": edge_id},
    )
    inputs = [{"changeset_id": changeset_id, "kind": "edge", "source": cs["source"]}]
    changes = bool(item["fields"])  # none: the correction is confirmed, the data stay as they are
    record_id = add_record(
        db,
        "network_changeset",
        note=BASE_NOTE,
        municipality_id=municipality,
        inputs=inputs,
        user_id=user_id,
    )
    finish_record(
        db,
        record_id,
        status="succeeded",
        outputs={"updated": [edge_id] if changes else [], "fields": item["fields"]},
        affected=[municipality] if changes else [],
        changed=changes,
        summary=msg(
            "hub.edge.summary" if changes else "hub.edge.confirm_summary",
            changeset=changeset_id,
            municipality=municipality,
            id=edge_id,
        ),
    )
    db.execute(
        text(
            "UPDATE hub_changesets SET status = 'approved', decided_by = :u, decided_at = now(), "
            "decision_comment = :c, record_id = :r WHERE id = :id"
        ),
        {"u": user_id, "c": comment, "r": record_id, "id": changeset_id},
    )
    check_id = add_record(
        db,
        "network_check",
        note=BASE_NOTE,
        municipality_id=municipality,
        inputs=inputs,
        user_id=user_id,
    )
    job_id = runner.submit(CHECK_JOB_KIND, {"record_id": check_id, "municipality_id": municipality})
    db.execute(
        text("UPDATE hub_processing_records SET job_id = CAST(:j AS uuid) WHERE id = :id"),
        {"j": job_id, "id": check_id},
    )
    return {"record_id": record_id, "check_record_id": check_id}


# --- Connectivity (ADR 0024) -----------------------------------------------------------------


def network_edge(
    edge_id: str,
    from_node: str,
    to_node: str,
    times: Mapping[str, tuple[float | None, float | None]],
) -> NetworkEdge:
    """A core edge from its times per mode: (minutes from → to, minutes to → from)."""
    return NetworkEdge(
        edge_id,
        from_node,
        to_node,
        {TransportMode(m): t for m, (t, _) in times.items() if t is not None},
        reverse_travel_time_min={TransportMode(m): back for m, (_, back) in times.items()},
    )


def connectivity_checks(edges: Sequence[NetworkEdge], units: Mapping[str, str]) -> list[Check]:
    """Check strongly connected components per mode (ADR 0024).

    Warn about unit nodes off the main network, naming whether they cannot come back, cannot
    leave, or neither.

    Args:
        edges: The network.
        units: Spatial unit → its network node; for a further origin of a unit (OQ-51),
            ``unit/origin`` → the origin's node (:func:`~.origins.origin_label`).
    """
    found: list[Check] = []
    codes = {
        "no_return": "hub.base.unit_no_return",
        "no_exit": "hub.base.unit_no_exit",
        "disconnected": "hub.base.unit_disconnected",
    }
    for mode in (TransportMode.WALK, TransportMode.CAR):
        graph = directed_graph(edges, mode)
        parts = strong_components(graph)
        found.append(check("hub.base.components", "info", mode=mode.value, count=parts))
        for unit, problem in sorted(reach_problems(graph, units).items()):
            found.append(
                check(codes[problem], "warning", id=unit, node=units[unit], mode=mode.value)
            )
    return found


def _area(db: Session, municipality_id: str) -> list[str]:
    """The municipalities of the base step that covers this one: its own, or a neighbour's."""
    area = db.execute(
        text(
            "SELECT outputs->'area_municipalities' FROM hub_processing_records "
            "WHERE kind = 'onboarding_base' AND status = 'succeeded' "
            "AND outputs->'area_municipalities' ? :m "
            "ORDER BY (municipality_id = :m) DESC, finished_at DESC, id DESC LIMIT 1"
        ),
        {"m": municipality_id},
    ).scalar_one_or_none()
    return sorted({municipality_id, *(area or [])})


def run_network_check(
    engine: Engine, settings: Settings, ctx: JobContext, payload: Mapping[str, Any]
) -> None:
    """Worker handler of ``hub_network_check``: the connectivity check on the curated network.

    The network and the spatial units are those of the area of the municipality's latest base step
    (the municipality and its neighbours), as they are now, corrections included.
    """
    record_id, municipality = int(payload["record_id"]), str(payload["municipality_id"])
    with Session(engine) as db:
        try:
            ctx.progress(0.1)
            area = _area(db, municipality)
            rows = db.execute(
                text(
                    "SELECT layer, feature_id, properties FROM hub_features "
                    "WHERE layer IN ('network_edges', 'spatial_units', 'origins') "
                    "AND valid_to IS NULL AND municipality_id = ANY(:a)"
                ),
                {"a": area},
            )
            edges: list[NetworkEdge] = []
            units: dict[str, str] = {}
            origins: dict[str, tuple[str, str]] = {}
            for layer, fid, props in rows:
                if layer == "origins":
                    origins[str(fid)] = (str(props["unit_id"]), str(props["node_id"]))
                    continue
                if layer == "spatial_units":
                    if props.get("centroid_node_id"):
                        units[str(fid)] = str(props["centroid_node_id"])
                    continue
                state = _state(props)
                times = {m: (state[_columns(m)[0]], state[_columns(m)[1]]) for m in MODES}
                edges.append(
                    network_edge(
                        str(fid), str(state["from_node_id"]), str(state["to_node_id"]), times
                    )
                )
            ctx.progress(0.4)
            checks = connectivity_checks(edges, with_origins(units, origins))
            ctx.progress(0.9)
        except BaseException as exc:
            db.rollback()
            if isinstance(exc, JobCancelledError):
                entry = check("hub.edge.check_cancelled", "error")
            else:
                entry = check("hub.edge.check_failed", "error", detail=type(exc).__name__)
            finish_record(
                db,
                record_id,
                status="failed",
                checks=[entry],
                summary=entry["message"],
                job_id=ctx.job_id,
            )
            db.commit()
            raise
        finish_record(
            db,
            record_id,
            status="succeeded",
            checks=checks,
            outputs={"area_municipalities": area},
            summary=msg(
                "hub.edge.check_summary",
                municipality=municipality,
                count=sum(1 for c in checks if c["severity"] == "warning"),
            ),
            job_id=ctx.job_id,
        )
        db.commit()


# --- The base step ---------------------------------------------------------------------------


def apply_corrections(db: Session) -> tuple[dict[str, dict[str, Any]], list[Check]]:
    """Put the approved corrections on the edges a base step just read (table ``hb_edge``).

    Returns:
        Edge id → its ``_corrected`` property for the curated store, and the checks: how many
        corrected edges were kept (info); and, as warnings, corrections that were not kept (the
        source draws the edge between other nodes or the other way round, or no mode could use
        the edge any more) and source values that changed since the correction. Both directions
        of a mode are judged together. A correction the source now agrees with is dropped: the
        source carries it.
    """
    lock_corrections(db, exclusive=False)
    kept: dict[str, dict[str, Any]] = {}
    checks: list[Check] = []
    rows = db.execute(
        text(
            "SELECT f.feature_id, f.properties, e.code, e.key, e.a, e.b, e.walk, e.walk_tf, e.car, "
            "e.car_tf, e.closable FROM hub_features f JOIN hb_edge e ON e.code = f.feature_id "
            "OR (e.code IS NULL AND e.key = f.properties->>'_source_key') "
            "WHERE f.layer = 'network_edges' AND f.properties ? '_corrected' "
            "ORDER BY f.feature_id"
        )
    ).mappings()
    for row in rows.all():
        edge_id, props = str(row["feature_id"]), row["properties"]
        if (row["a"], row["b"]) != (props.get("from_node_id"), props.get("to_node_id")):
            checks.append(check("hub.base.correction_dropped", "warning", id=edge_id))
            continue
        old = props["_corrected"]
        now = {f: row[_COLUMNS[f]] for f in FIELDS}
        values: dict[str, Any] = {}
        source: dict[str, Any] = {}
        changed: list[str] = []
        for group, names in _GROUPS.items():
            if names[0] not in old["values"]:
                continue
            wanted = {f: old["values"][f] for f in names}
            given = {f: now[f] for f in names}
            if wanted == given:
                continue
            values |= wanted
            source |= given
            if group in old.get("source_changed", ()) or any(
                given[f] != old["source"][f] for f in names
            ):
                changed.append(group)
        if not values:
            continue
        if all(_direction({**now, **values}, mode) == "none" for mode in MODES):
            checks.append(check("hub.base.correction_no_mode", "warning", id=edge_id))
            continue
        kept[edge_id] = {"values": values, "source": source}
        if changed:  # the warning stays until someone corrects the edge again or confirms it
            kept[edge_id]["source_changed"] = changed
            checks.append(check("hub.base.correction_source_changed", "warning", id=edge_id))
        db.execute(
            text(
                f"UPDATE hb_edge SET {', '.join(f'{_COLUMNS[f]} = :{f}' for f in values)} "
                "WHERE key = :key AND a = :a AND b = :b AND code IS NOT DISTINCT FROM :code"
            ),
            {**values, "key": row["key"], "a": row["a"], "b": row["b"], "code": row["code"]},
        )
    if kept:
        checks.append(check("hub.base.corrections_kept", "info", count=len(kept)))
    return kept, checks
